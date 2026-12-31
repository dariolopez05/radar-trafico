"""Une todos los pasos: leer, detectar, seguir, contar, medir, pixelar, dibujar y exportar."""

from collections import Counter
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path

import numpy as np
import supervision as sv

from radar.calibracion import Calibrador
from radar.calor import FOTOGRAMAS_FONDO, MapaCalor, Medida, fondo_sin_trafico
from radar.config import Escena
from radar.conteo import Contador, Cruce, ZonaCalzada
from radar.detector import CLASES, PERSONA, Detector, Tamano
from radar.dibujo import Dibujante, DibujanteConteo
from radar.imagenes import guardar_imagen
from radar.movimiento import FiltroInmoviles
from radar.privacidad import Pixelador
from radar.seguimiento import Seguidor
from radar.velocidad import EstimadorVelocidad
from radar.vertical import MARGEN_SUPERIOR, RESOLUCION_VERTICAL, TAMANO_LETRA, elegir_encuadre
from radar.video import ErrorVideo, EscritorVideo, leer_fotogramas, leer_info, normalizar_video

CARPETA_TEMPORAL = Path("datos/normalizados")


@dataclass(frozen=True)
class Posicion:
    """Dónde apoya un vehículo en la calzada en un fotograma."""

    fotograma: int
    identificador: int
    pixeles: tuple[float, float]
    # None fuera del tramo calibrado.
    metros: tuple[float, float] | None


@dataclass
class Resumen:
    fotogramas: int = 0
    # None si el archivo no declara cuántos tiene.
    esperados: int | None = None
    # Cuántos fotogramas se ha visto cada ID. Muchos ID breves indican un seguimiento malo.
    duracion_por_id: Counter[int] = field(default_factory=Counter)
    tipo_por_id: dict[int, str] = field(default_factory=dict)
    fps: float = 0
    cruces: list[Cruce] = field(default_factory=list)
    # Por línea y sentido, cuántos vehículos de cada tipo.
    totales: dict[tuple[str, str], Counter[str]] = field(default_factory=dict)

    # km/h estimados. Faltan los vehículos sin una medida fiable.
    velocidad_por_id: dict[int, float] = field(default_factory=dict)
    posiciones: list[Posicion] = field(default_factory=list)

    @property
    def incompleto(self) -> bool:
        """Un vídeo dañado deja de leerse antes de tiempo sin dar error.

        Se toleran dos fotogramas porque algunos archivos no declaran la cifra exacta.
        """
        return self.esperados is not None and self.fotogramas < self.esperados - 2


@dataclass
class Paso:
    """Lo que se sabe después de analizar un fotograma."""

    fotograma: np.ndarray
    vehiculos: sv.Detections
    nuevos: list[Cruce]
    velocidades: dict[int, float]
    posiciones: list[Posicion]
    # Metros donde está lo que `FiltroInmoviles` no muestra: puede ser un vehículo averiado.
    ocultos: list[tuple[float, float]] = field(default_factory=list)


class Analizador:
    """La cadena que comparten los vídeos y el directo: de un fotograma a vehículos medidos."""

    def __init__(
        self,
        fps: float,
        escena: Escena | None,
        modelo: Tamano = "medium",
        pixelar: bool = True,
        con_saltos: bool = False,
    ) -> None:
        """`con_saltos` indica que pueden faltar fotogramas, como en el directo."""
        self._fps = fps
        self._con_saltos = con_saltos
        # Umbral bajo a propósito: el seguidor aprovecha las detecciones dudosas y el pixelado
        # debe cubrir todo lo posible.
        self._detector = Detector(modelo, confianza=0.25)
        self._seguidor = Seguidor(fps)
        self._filtro = FiltroInmoviles()
        self._pixelador = Pixelador() if pixelar else None
        self._zona = ZonaCalzada(escena.zona) if escena else None
        self._contador = Contador(escena.lineas, fps) if escena else None
        self._calibrador = self._estimador = None
        if escena and escena.calibracion:
            self._calibrador = Calibrador(escena.calibracion)
            self._estimador = EstimadorVelocidad(self._calibrador, fps)

    def procesar(self, fotograma: np.ndarray, indice: int) -> Paso:
        """`indice` es el número real del fotograma en el vídeo. Puede modificar el fotograma."""
        detecciones = self._detector.detectar(fotograma)
        seguidos = self._seguidor.actualizar(
            detecciones[detecciones.class_id != PERSONA],
            indice / self._fps if self._con_saltos else None,
        )
        vehiculos = self._filtro.filtrar(seguidos)
        nuevos: list[Cruce] = []
        if self._zona and self._contador:
            vehiculos = self._zona.filtrar(vehiculos)
            nuevos = self._contador.actualizar(
                self._zona.filtrar(seguidos),
                indice,
                en_marcha=set(vehiculos.tracker_id.tolist()),
            )
        velocidades: dict[int, float] = {}
        posiciones = []
        apoyos = vehiculos.get_anchors_coordinates(sv.Position.BOTTOM_CENTER)
        for identificador, (x, y) in zip(vehiculos.tracker_id, apoyos, strict=True):
            id_, punto, metros = int(identificador), (float(x), float(y)), None
            if self._calibrador and self._estimador and self._calibrador.contiene(punto):
                metros = tuple(self._calibrador.a_metros(np.array([punto]))[0].tolist())
                velocidad = self._estimador.actualizar(id_, punto, indice)
                if velocidad is not None:
                    velocidades[id_] = velocidad
            posiciones.append(Posicion(indice, id_, punto, metros))
        ocultos = []
        if self._calibrador:
            quietos = seguidos[~np.isin(seguidos.tracker_id, vehiculos.tracker_id)]
            for x, y in quietos.get_anchors_coordinates(sv.Position.BOTTOM_CENTER):
                if self._calibrador.contiene((float(x), float(y))):
                    ocultos.append(tuple(self._calibrador.a_metros(np.array([(x, y)]))[0].tolist()))
        # Se pixela aquí para que nadie pueda dibujar ni guardar un fotograma sin proteger.
        if self._pixelador:
            fotograma = self._pixelador.aplicar(fotograma, detecciones)
        return Paso(fotograma, vehiculos, nuevos, velocidades, posiciones, ocultos)

    @property
    def cruces(self) -> list[Cruce]:
        return self._contador.cruces if self._contador else []

    def totales(self) -> dict[tuple[str, str], Counter[int]]:
        return self._contador.totales() if self._contador else {}

    def medianas(self) -> dict[int, float]:
        return self._estimador.medianas() if self._estimador else {}


def procesar_video(
    entrada: Path,
    salida: Path,
    modelo: Tamano = "medium",
    audio: bool = False,
    maximo: int | None = None,
    al_avanzar: Callable[[int, int | None], None] | None = None,
    pixelar: bool = True,
    escena: Escena | None = None,
    calor: bool = False,
    vertical: Path | None = None,
) -> Resumen:
    """Escribe el vídeo analizado en `salida`.

    Con `calor` añade dos imágenes a su lado; con `vertical`, otro vídeo en formato 9:16.
    """
    if vertical and vertical.resolve() == salida.resolve():
        raise ErrorVideo("El vídeo vertical no puede ser el mismo archivo que la salida")
    if entrada.resolve() in {salida.resolve(), vertical and vertical.resolve()}:
        raise ErrorVideo("La salida no puede ser el mismo archivo que la entrada")
    video = normalizar_video(entrada, CARPETA_TEMPORAL)
    info = leer_info(video)
    total = min(filter(None, (info.fotogramas, maximo)), default=None)
    resumen = Resumen(esperados=total, fps=float(info.fps))

    fotogramas = islice(leer_fotogramas(video), maximo)
    primero = next(fotogramas, None)
    if primero is None:
        raise ErrorVideo(f"El vídeo no tiene fotogramas legibles: {entrada}")
    # Se mide el fotograma y no el archivo: OpenCV ya aplica el giro de los vídeos verticales.
    resolucion = (primero.shape[1], primero.shape[0])

    if escena:
        escena.comprobar_resolucion(resolucion)

    analizador = Analizador(float(info.fps), escena, modelo, pixelar)
    dibujante = Dibujante(resolucion, float(info.fps))
    if escena:
        dibujante_conteo = DibujanteConteo(escena, resolucion, float(info.fps))
    mapa = MapaCalor(resolucion, float(info.fps)) if calor else None
    muestras: list[np.ndarray] = []
    # Sin saber la duración, una muestra cada 10 segundos.
    cada = max(1, total // FOTOGRAMAS_FONDO) if total else round(float(info.fps) * 10)
    segundo_escritor = nullcontext()
    if vertical:
        encuadre = elegir_encuadre(resolucion, escena)
        segundo_escritor = EscritorVideo(
            vertical, RESOLUCION_VERTICAL, info.fps, video if audio else None
        )
        dibujante_vertical = Dibujante(RESOLUCION_VERTICAL, float(info.fps), TAMANO_LETRA)
        if escena:
            conteo_vertical = DibujanteConteo(
                encuadre.escena(escena), RESOLUCION_VERTICAL, float(info.fps), MARGEN_SUPERIOR
            )

    principal = EscritorVideo(salida, resolucion, info.fps, video if audio else None)
    with principal as escritor, segundo_escritor as escritor_vertical:
        fotograma: np.ndarray | None = primero
        while fotograma is not None:
            paso = analizador.procesar(fotograma, resumen.fotogramas)
            fotograma, vehiculos, velocidades = paso.fotograma, paso.vehiculos, paso.velocidades
            resumen.posiciones += paso.posiciones
            if mapa:
                mapa.acumular(vehiculos, resumen.fotogramas)
            if mapa and resumen.fotogramas % cada == 0 and len(muestras) < FOTOGRAMAS_FONDO:
                muestras.append(fotograma.copy())
            if vertical:
                imagen = dibujante_vertical.dibujar(
                    encuadre.fotograma(fotograma), encuadre.detecciones(vehiculos), velocidades
                )
                if escena:
                    imagen = conteo_vertical.dibujar(
                        imagen, analizador.totales(), {cruce.linea for cruce in paso.nuevos}
                    )
                escritor_vertical.escribir(imagen)
            fotograma = dibujante.dibujar(fotograma, vehiculos, velocidades)
            if escena:
                cruzadas = {cruce.linea for cruce in paso.nuevos}
                fotograma = dibujante_conteo.dibujar(fotograma, analizador.totales(), cruzadas)
            escritor.escribir(fotograma)

            resumen.fotogramas += 1
            for identificador, clase in zip(vehiculos.tracker_id, vehiculos.class_id, strict=True):
                resumen.duracion_por_id[int(identificador)] += 1
                resumen.tipo_por_id[int(identificador)] = CLASES[int(clase)]
            if al_avanzar:
                al_avanzar(resumen.fotogramas, total)
            fotograma = next(fotogramas, None)
    if escena:
        resumen.cruces = analizador.cruces
        resumen.totales = {
            clave: Counter({CLASES[tipo]: n for tipo, n in tipos.items()})
            for clave, tipos in analizador.totales().items()
        }
    resumen.velocidad_por_id = analizador.medianas()
    if mapa:
        fondo = fondo_sin_trafico(muestras)
        for medida in ("paso", "permanencia"):
            guardar_imagen(ruta_calor(salida, medida), mapa.exportar(fondo, medida))
    return resumen


def ruta_calor(salida: Path, medida: Medida) -> Path:
    return salida.with_name(f"{salida.stem}_calor_{medida}.jpg")

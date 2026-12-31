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

    # Umbral bajo a propósito: el seguidor aprovecha las detecciones dudosas y el pixelado
    # debe cubrir todo lo posible.
    detector = Detector(modelo, confianza=0.25)
    seguidor = Seguidor(float(info.fps))
    filtro = FiltroInmoviles()
    pixelador = Pixelador()
    dibujante = Dibujante(resolucion, float(info.fps))
    if escena:
        zona = ZonaCalzada(escena.zona)
        contador = Contador(escena.lineas, float(info.fps))
        dibujante_conteo = DibujanteConteo(escena, resolucion, float(info.fps))
    calibrador = estimador = None
    if escena and escena.calibracion:
        calibrador = Calibrador(escena.calibracion)
        estimador = EstimadorVelocidad(calibrador, float(info.fps))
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
            detecciones = detector.detectar(fotograma)
            seguidos = seguidor.actualizar(detecciones[detecciones.class_id != PERSONA])
            vehiculos = filtro.filtrar(seguidos)
            if escena:
                vehiculos = zona.filtrar(vehiculos)
                nuevos = contador.actualizar(
                    zona.filtrar(seguidos),
                    resumen.fotogramas,
                    en_marcha=set(vehiculos.tracker_id.tolist()),
                )
            velocidades = {}
            apoyos = vehiculos.get_anchors_coordinates(sv.Position.BOTTOM_CENTER)
            for identificador, (x, y) in zip(vehiculos.tracker_id, apoyos, strict=True):
                id_, punto, metros = int(identificador), (float(x), float(y)), None
                if calibrador and calibrador.contiene(punto):
                    metros = tuple(calibrador.a_metros(np.array([punto]))[0].tolist())
                    velocidad = estimador.actualizar(id_, punto, resumen.fotogramas)
                    if velocidad is not None:
                        velocidades[id_] = velocidad
                resumen.posiciones.append(Posicion(resumen.fotogramas, id_, punto, metros))
            if mapa:
                mapa.acumular(vehiculos, resumen.fotogramas)
            # Primero se pixela y después se dibuja, para no emborronar las etiquetas.
            if pixelar:
                fotograma = pixelador.aplicar(fotograma, detecciones)
            if mapa and resumen.fotogramas % cada == 0 and len(muestras) < FOTOGRAMAS_FONDO:
                muestras.append(fotograma.copy())
            if vertical:
                imagen = dibujante_vertical.dibujar(
                    encuadre.fotograma(fotograma), encuadre.detecciones(vehiculos), velocidades
                )
                if escena:
                    imagen = conteo_vertical.dibujar(
                        imagen, contador.totales(), {cruce.linea for cruce in nuevos}
                    )
                escritor_vertical.escribir(imagen)
            fotograma = dibujante.dibujar(fotograma, vehiculos, velocidades)
            if escena:
                cruzadas = {cruce.linea for cruce in nuevos}
                fotograma = dibujante_conteo.dibujar(fotograma, contador.totales(), cruzadas)
            escritor.escribir(fotograma)

            resumen.fotogramas += 1
            for identificador, clase in zip(vehiculos.tracker_id, vehiculos.class_id, strict=True):
                resumen.duracion_por_id[int(identificador)] += 1
                resumen.tipo_por_id[int(identificador)] = CLASES[int(clase)]
            if al_avanzar:
                al_avanzar(resumen.fotogramas, total)
            fotograma = next(fotogramas, None)
    if escena:
        resumen.cruces = contador.cruces
        resumen.totales = {
            clave: Counter({CLASES[tipo]: n for tipo, n in tipos.items()})
            for clave, tipos in contador.totales().items()
        }
    if estimador:
        resumen.velocidad_por_id = estimador.medianas()
    if mapa:
        fondo = fondo_sin_trafico(muestras)
        for medida in ("paso", "permanencia"):
            guardar_imagen(ruta_calor(salida, medida), mapa.exportar(fondo, medida))
    return resumen


def ruta_calor(salida: Path, medida: Medida) -> Path:
    return salida.with_name(f"{salida.stem}_calor_{medida}.jpg")

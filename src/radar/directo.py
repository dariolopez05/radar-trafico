"""Analiza una cámara pública en directo. No guarda imágenes ni datos en el disco."""

import logging
import subprocess
import threading
import time
import tomllib
from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING, Literal

import cv2
import numpy as np

from radar.avisos import Aviso, TipoAviso, Vigilante
from radar.carriles import carril_de, separar_carriles
from radar.config import Escena
from radar.video import ErrorVideo, medir_emision

if TYPE_CHECKING:
    from radar.pipeline import Paso

_registro = logging.getLogger(__name__)

# La mitad de los 25 de la cámara: la GPU no llega a analizarlos todos en tiempo real.
FPS = 12.5
# Al cerrar la página o cambiar de vista se para solo, para no dejar la GPU ocupada.
ESPERA_SIN_PUBLICO_S = 60
INTENTOS = 5
PAUSA_INTENTO_S = 3
ULTIMOS_VEHICULOS = 200
OLVIDO_S = 10
SENTIDOS = {True: "se acerca", False: "se aleja"}
# Fotogramas en espera. Si la GPU no da abasto se pierden los más viejos: es mejor saltarse alguno
# que mostrar el tráfico cada vez con más retraso.
COLA = 6

Estado = Literal["conectando", "en_directo", "reconectando", "parado", "error"]


@dataclass(frozen=True)
class Camara:
    id: str
    nombre: str
    url: str
    escena: str
    autor: str
    licencia: str
    enlace: str
    # Lo que conviene saber antes de fiarse de sus datos; el panel lo muestra.
    nota: str = ""


@dataclass(frozen=True)
class VehiculoDirecto:
    vehiculo: int
    tipo: str
    sentido: str
    linea: str
    # Hora del ordenador al analizarlo; el vídeo llega con unos segundos de retraso.
    hora: str
    carril: int | None
    velocidad_kmh: float | None
    separacion_s: float | None


@dataclass(frozen=True)
class AvisoDirecto:
    numero: int
    tipo: TipoAviso
    vehiculo: int | None
    # Coche, camión... o None en un atasco.
    clase: str | None
    carril: int | None
    en_arcen: bool
    sentido: str | None
    hora: str
    segundos: float
    activo: bool


@dataclass(frozen=True)
class Situacion:
    camara: str
    estado: Estado
    error: str | None
    segundos: float
    fps: float
    totales: dict[str, int]
    # Del más reciente al más antiguo.
    vehiculos: list[VehiculoDirecto]
    avisos: list[AvisoDirecto]
    # Los que esta escena permite detectar.
    vigilados: tuple[TipoAviso, ...]


@dataclass
class _Visto:
    """Lo que se va sabiendo de un vehículo mientras está en la imagen."""

    tipo: str
    fotograma: int
    # La primera línea que cruzó: solo cuenta en ella, aunque después cruce otras.
    linea: str | None = None
    anchos: list[float] = field(default_factory=list)
    velocidades: list[float] = field(default_factory=list)


@dataclass(frozen=True)
class _Cruce:
    vehiculo: int
    linea: str
    sentido: str
    segundo: float
    hora: str
    # Compartido con el seguimiento: sigue afinando la velocidad después de cruzar.
    datos: _Visto


def cargar_camaras(ruta: Path) -> dict[str, Camara]:
    if not ruta.is_file():
        return {}
    datos = tomllib.loads(ruta.read_text(encoding="utf-8"))
    return {c["id"]: Camara(**c) for c in datos.get("camaras", [])}


class Emision:
    """Los fotogramas de una emisión, al ritmo pedido y según llegan."""

    def __init__(self, url: str, resolucion: tuple[int, int], fps: float) -> None:
        self._ancho, self._alto = resolucion
        orden = ["ffmpeg", "-v", "error", "-rw_timeout", "15000000"]
        # -re reparte los fotogramas en el tiempo: la emisión llega a trozos de varios segundos.
        orden += ["-re", "-i", url, "-an", "-vf", f"fps={fps}"]
        orden += ["-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
        try:
            self._proceso = subprocess.Popen(
                orden, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
            )
        except FileNotFoundError as error:
            raise ErrorVideo("No se encuentra ffmpeg: instala FFmpeg") from error

    def __iter__(self) -> Iterator[np.ndarray]:
        tamano = self._ancho * self._alto * 3
        while len(datos := self._proceso.stdout.read(tamano)) == tamano:
            # La copia hace falta para poder dibujar: los bytes leídos no se pueden modificar.
            yield np.frombuffer(datos, np.uint8).reshape(self._alto, self._ancho, 3).copy()

    def cerrar(self) -> None:
        self._proceso.kill()
        self._proceso.wait()
        self._proceso.stdout.close()


def recientes(fotogramas: Iterable[np.ndarray]) -> Iterator[tuple[int, np.ndarray]]:
    """Los fotogramas con su número real, saltándose los que no dé tiempo a analizar."""
    cola: deque[tuple[int, np.ndarray]] = deque(maxlen=COLA)
    aviso = threading.Condition()
    terminado = False

    def leer() -> None:
        nonlocal terminado
        try:
            for par in enumerate(fotogramas):
                with aviso:
                    cola.append(par)
                    aviso.notify()
        except (OSError, ValueError):
            _registro.debug("La emisión se ha cerrado mientras se leía")
        finally:
            with aviso:
                terminado = True
                aviso.notify()

    threading.Thread(target=leer, daemon=True).start()
    while True:
        with aviso:
            aviso.wait_for(lambda: cola or terminado)
            if not cola:
                return
            par = cola.popleft()
        yield par


class Directo:
    """Una sesión con una cámara: arranca al crearla y termina con `parar` o sin público."""

    def __init__(self, camara: Camara, escena: Escena) -> None:
        self.camara = camara
        self._escena = escena
        self._fin = threading.Event()
        self._candado = threading.Lock()
        self._emision: Emision | None = None
        self._estado: Estado = "conectando"
        self._error: str | None = None
        self._inicio = self._ultima_visita = time.monotonic()
        self._final: float | None = None
        self._vistos: dict[int, _Visto] = {}
        self._cruces: deque[_Cruce] = deque(maxlen=ULTIMOS_VEHICULOS)
        # Desde cero para que el panel enseñe todos los sentidos desde el principio.
        self._totales = {s: 0 for linea in escena.lineas for s in linea.sentidos}
        self._vigilante = Vigilante(escena.calibracion)
        # Por número de aviso: la hora en que empezó y el tipo de vehículo.
        self._datos_aviso: dict[int, tuple[str, str | None]] = {}
        self._segundo = 0.0
        self._ritmo: deque[float] = deque(maxlen=round(FPS * 4))
        self._imagen: tuple[int, bytes] = (0, b"")
        self._hilo = threading.Thread(target=self._ejecutar, daemon=True)
        self._hilo.start()

    @property
    def activo(self) -> bool:
        return self._hilo.is_alive()

    def parar(self, espera: float | None = None) -> None:
        self._fin.set()
        with self._candado:
            if self._emision:
                # Sin esto, el hilo seguiría esperando al siguiente fotograma.
                self._emision.cerrar()
                self._emision = None
        if espera is not None:
            self._hilo.join(espera)

    def imagen(self) -> tuple[int, bytes]:
        """El último fotograma en JPEG, sin pixelar, con un número que cambia en cada uno."""
        self._ultima_visita = time.monotonic()
        return self._imagen

    def situacion(self, visita: bool = True) -> Situacion:
        """Sin `visita` se puede consultar el estado sin impedir que se pare por falta de público."""
        if visita:
            self._ultima_visita = time.monotonic()
        with self._candado:
            cruces = list(self._cruces)
            anchos = [float(np.mean(c.datos.anchos)) if c.datos.anchos else None for c in cruces]
            velocidades = [
                median(c.datos.velocidades) if c.datos.velocidades else None for c in cruces
            ]
            totales = dict(self._totales)
            ritmo = list(self._ritmo)
            avisos = [self._describir(a) for a in reversed(self._vigilante.avisos)]
        calibracion = self._escena.calibracion
        limites = calibracion.limites_carriles_m if calibracion else None
        if limites is None:
            limites = separar_carriles([a for a in anchos if a is not None])
        anteriores: dict[tuple[str, str, int], float] = {}
        vehiculos = []
        for cruce, ancho, velocidad in zip(cruces, anchos, velocidades, strict=True):
            carril = separacion = None
            if limites is not None and ancho is not None:
                carril = carril_de(ancho, limites)
                via = (cruce.linea, cruce.sentido, carril)
                if via in anteriores:
                    separacion = cruce.segundo - anteriores[via]
                anteriores[via] = cruce.segundo
            vehiculos.append(
                VehiculoDirecto(
                    vehiculo=cruce.vehiculo,
                    tipo=cruce.datos.tipo,
                    linea=cruce.linea,
                    sentido=cruce.sentido,
                    hora=cruce.hora,
                    carril=carril,
                    velocidad_kmh=velocidad,
                    separacion_s=separacion,
                )
            )
        duracion = ritmo[-1] - ritmo[0] if len(ritmo) > 1 else 0
        return Situacion(
            camara=self.camara.id,
            estado=self._estado,
            error=self._error,
            segundos=(self._final or time.monotonic()) - self._inicio,
            fps=(len(ritmo) - 1) / duracion if duracion else 0,
            totales=totales,
            vehiculos=vehiculos[::-1],
            avisos=avisos,
            vigilados=self._vigilante.vigilados,
        )

    def _describir(self, aviso: Aviso) -> AvisoDirecto:
        hora, clase = self._datos_aviso[aviso.numero]
        return AvisoDirecto(
            numero=aviso.numero,
            tipo=aviso.tipo,
            vehiculo=aviso.vehiculo,
            clase=clase,
            carril=aviso.carril,
            en_arcen=aviso.en_arcen,
            sentido=None if aviso.se_acerca is None else SENTIDOS[aviso.se_acerca],
            hora=hora,
            segundos=(self._segundo if aviso.fin is None else aviso.fin) - aviso.inicio,
            activo=aviso.fin is None and self.activo,
        )

    def _ejecutar(self) -> None:
        try:
            self._analizar()
            self._estado = "parado"
        except Exception as error:  # noqa: BLE001 - cualquier fallo debe llegar al panel
            if self._fin.is_set():
                # Al parar se corta la emisión, y eso puede dar un error que no importa.
                self._estado = "parado"
            else:
                _registro.exception("El directo ha fallado")
                self._error = str(error) or type(error).__name__
                self._estado = "error"
        finally:
            self._final = time.monotonic()

    def _analizar(self) -> None:
        # Carga PyTorch, que tarda: el panel no debe esperar.
        from radar.dibujo import Dibujante, DibujanteConteo
        from radar.pipeline import Analizador

        self._comprobar_medidas()
        resolucion = self._escena.resolucion
        # Sin pixelar por decisión del usuario: solo se ve en este ordenador y no se guarda nada.
        analizador = Analizador(FPS, self._escena, pixelar=False, con_saltos=True)
        dibujante = Dibujante(resolucion, FPS)
        conteo = DibujanteConteo(self._escena, resolucion, FPS)
        indice = fallos = 0
        while not self._fin.is_set():
            corte = time.monotonic()
            inicio = indice
            for numero, fotograma in self._conectar():
                indice = inicio + numero
                if fallos or self._estado != "en_directo":
                    fallos, self._estado = 0, "en_directo"
                paso = analizador.procesar(fotograma, indice)
                imagen = dibujante.dibujar(paso.fotograma, paso.vehiculos, paso.velocidades)
                imagen = conteo.dibujar(
                    imagen, analizador.totales(), {c.linea for c in paso.nuevos}
                )
                self._anotar(paso, indice)
                self._publicar(imagen, indice)
                corte = time.monotonic()
                if self._fin.is_set() or corte - self._ultima_visita > ESPERA_SIN_PUBLICO_S:
                    self.parar()
                    return
            if self._fin.is_set():
                return
            fallos += 1
            if fallos > INTENTOS:
                raise ErrorVideo("La cámara no responde. Puede estar cortada: prueba más tarde")
            self._estado = "reconectando"
            with self._candado:
                self._vigilante.cortar(self._segundo)
            self._fin.wait(PAUSA_INTENTO_S)
            # Lo que se veía antes del corte ya no está: se dejan pasar fotogramas vacíos para que
            # nadie herede el ID, y con él la velocidad, de otro vehículo.
            vacio = np.zeros((resolucion[1], resolucion[0], 3), np.uint8)
            indice += 1 + round((time.monotonic() - corte) * FPS)
            for _ in range(round(FPS * 2)):
                analizador.procesar(vacio.copy(), indice)
                indice += 1

    def _comprobar_medidas(self) -> None:
        for intento in range(INTENTOS):
            try:
                self._escena.comprobar_resolucion(medir_emision(self.camara.url))
                return
            except ErrorVideo:
                if intento == INTENTOS - 1 or self._fin.wait(PAUSA_INTENTO_S):
                    raise

    def _conectar(self) -> Iterator[tuple[int, np.ndarray]]:
        with self._candado:
            if self._fin.is_set():
                return
            emision = self._emision = Emision(self.camara.url, self._escena.resolucion, FPS)
        try:
            yield from recientes(emision)
        finally:
            with self._candado:
                if self._emision is emision:
                    emision.cerrar()
                    self._emision = None

    def _anotar(self, paso: "Paso", indice: int) -> None:
        from radar.detector import CLASES

        ids, clases = paso.vehiculos.tracker_id.tolist(), paso.vehiculos.class_id.tolist()
        with self._candado:
            for identificador, clase in zip(ids, clases, strict=True):
                visto = self._vistos.setdefault(identificador, _Visto(CLASES[clase], indice))
                visto.tipo, visto.fotograma = CLASES[clase], indice
            for posicion in paso.posiciones:
                if posicion.metros:
                    self._vistos[posicion.identificador].anchos.append(posicion.metros[0])
            for identificador, velocidad in paso.velocidades.items():
                self._vistos[identificador].velocidades.append(velocidad)
            for cruce in paso.nuevos:
                self._cruces.append(
                    _Cruce(
                        vehiculo=cruce.identificador,
                        linea=cruce.linea,
                        sentido=cruce.sentido,
                        segundo=indice / FPS,
                        hora=datetime.now().astimezone().isoformat(timespec="seconds"),
                        datos=self._vistos[cruce.identificador],
                    )
                )
                visto = self._vistos[cruce.identificador]
                visto.linea = visto.linea or cruce.linea
                if visto.linea == cruce.linea:
                    self._totales[cruce.sentido] += 1
            self._vigilar(paso, indice / FPS)
            # El directo puede durar horas: se olvida a los que ya se han ido.
            limite = indice - FPS * OLVIDO_S
            for identificador in [i for i, v in self._vistos.items() if v.fotograma < limite]:
                del self._vistos[identificador]

    def _vigilar(self, paso: "Paso", segundo: float) -> None:
        self._segundo = segundo
        self._vigilante.actualizar(
            {p.identificador: p.metros for p in paso.posiciones if p.metros},
            paso.velocidades,
            segundo,
            paso.ocultos,
        )
        ahora = datetime.now().astimezone()
        guardados = {}
        for aviso in self._vigilante.avisos:
            if aviso.numero in self._datos_aviso:
                guardados[aviso.numero] = self._datos_aviso[aviso.numero]
                continue
            hora = ahora - timedelta(seconds=segundo - aviso.inicio)
            clase = None if aviso.vehiculo is None else self._vistos[aviso.vehiculo].tipo
            guardados[aviso.numero] = (hora.isoformat(timespec="seconds"), clase)
        self._datos_aviso = guardados

    def _publicar(self, imagen: np.ndarray, indice: int) -> None:
        _, datos = cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, 82])
        with self._candado:
            self._ritmo.append(time.monotonic())
            self._imagen = (indice + 1, datos.tobytes())

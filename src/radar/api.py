"""Sirve los análisis guardados y el panel web, solo en este ordenador."""

import asyncio
import csv
import io
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from radar.almacen import BASE_DATOS, Almacen, Analisis, CruceGuardado, PuntoRecorrido, Situacion
from radar.config import ErrorEscena, Escena, cargar_escena
from radar.directo import Camara, Directo, cargar_camaras
from radar.directo import Situacion as SituacionDirecto
from radar.trabajos import Avance, Gestor, Ocupado, Trabajo
from radar.video import ErrorVideo, medir_resolucion

MODELO = "medium"
EXTENSIONES = {".mp4", ".mov", ".mkv", ".avi", ".webm"}


@dataclass(frozen=True)
class Carpetas:
    base_datos: Path = BASE_DATOS
    videos: Path = Path("datos/videos")
    salidas: Path = Path("datos/salidas")
    escenas: Path = Path("escenas")
    web: Path = Path("web/out")
    camaras: Path = Path("camaras.toml")


class Peticion(BaseModel):
    video: str
    escena: str


class PeticionDirecto(BaseModel):
    camara: str


class VideoDisponible(BaseModel):
    nombre: str
    resolucion: tuple[int, int]
    # Solo las que tienen la misma resolución: con otra, las líneas caerían en otro sitio.
    escenas: list[str]


class Detalle(BaseModel):
    analisis: Analisis
    cruces: list[CruceGuardado]
    # El de la escena del análisis; None si no se conoce o la escena ya no existe.
    limite_kmh: int | None


Procesar = Callable[[Path, Path, Path, Escena, Avance, Almacen], int]


def _decimal(valor: float | None, cifras: int) -> str:
    return "" if valor is None else f"{valor:.{cifras}f}".replace(".", ",")


def analizar_y_guardar(
    video: Path, ruta_escena: Path, salida: Path, escena: Escena, avisar: Avance, almacen: Almacen
) -> int:
    # Carga PyTorch, que tarda: el panel debe abrirse sin esperarlo.
    from radar.pipeline import procesar_video

    resumen = procesar_video(video, salida, MODELO, al_avanzar=avisar, escena=escena)
    return almacen.guardar(resumen, video, ruta_escena, MODELO, salida)


def crear_app(carpetas: Carpetas | None = None, procesar: Procesar = analizar_y_guardar) -> FastAPI:
    rutas = carpetas or Carpetas()
    almacen = Almacen(rutas.base_datos)
    gestor = Gestor()
    directo: Directo | None = None
    # El directo y los análisis comparten la GPU: nunca a la vez.
    turno = threading.Lock()

    @asynccontextmanager
    async def ciclo(_: FastAPI) -> AsyncIterator[None]:
        yield
        # Sin esto, al cerrar quedaría un vídeo a medias.
        gestor.cancelar(espera=10)
        if directo:
            directo.parar(espera=10)

    app = FastAPI(title="Radar de tráfico", lifespan=ciclo)
    # Impide que una web ajena llegue a la API haciendo pasar su dominio por este ordenador.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    def buscar(numero: int) -> Analisis:
        encontrado = next((a for a in almacen.listar() if a.id == numero), None)
        if encontrado is None:
            raise HTTPException(404, f"No existe el análisis {numero}")
        return encontrado

    def escenas() -> dict[str, tuple[Path, Escena]]:
        validas = {}
        for ruta in sorted(rutas.escenas.glob("*.toml")):
            try:
                validas[ruta.stem] = (ruta, cargar_escena(ruta))
            except ErrorEscena:
                continue  # Una escena dañada no debe impedir usar las demás.
        return validas

    def videos() -> dict[str, Path]:
        if not rutas.videos.is_dir():
            return {}
        archivos = sorted(rutas.videos.iterdir())
        return {r.name: r for r in archivos if r.suffix.lower() in EXTENSIONES}

    @app.get("/api/analisis")
    def listar() -> list[Analisis]:
        """Los análisis guardados, del más reciente al más antiguo."""
        return almacen.listar()[::-1]

    @app.get("/api/analisis/{numero}")
    def detalle(numero: int) -> Detalle:
        """Un análisis y todos sus cruces, con el instante, el carril y la velocidad."""
        analisis = buscar(numero)
        # Se lee de la escena, no del análisis: así vale también para los ya guardados.
        encontrada = escenas().get(Path(analisis.escena).stem) if analisis.escena else None
        return Detalle(
            analisis=analisis,
            cruces=almacen.cruces(numero),
            limite_kmh=encontrada[1].limite_kmh if encontrada else None,
        )

    @app.get("/api/analisis/{numero}/cruces.csv")
    def exportar(numero: int) -> Response:
        """Con punto y coma y coma decimal, para que Excel en español lo abra bien."""
        buscar(numero)
        texto = io.StringIO()
        tabla = csv.writer(texto, delimiter=";")
        tabla.writerow(
            ["segundo", "vehiculo", "tipo", "linea", "sentido", "carril", "velocidad_estimada_kmh"]
            + ["velocidad_minima", "velocidad_maxima", "separacion_s", "recorrido_m"]
            + ["aparece", "desaparece"]
        )
        for c in almacen.cruces(numero):
            tabla.writerow(
                [_decimal(c.segundo, 2), c.vehiculo, c.tipo, c.linea, c.sentido, c.carril or ""]
                + [_decimal(c.velocidad_kmh, 1), _decimal(c.velocidad_minima, 1)]
                + [_decimal(c.velocidad_maxima, 1), _decimal(c.separacion_s, 2)]
                + [_decimal(c.recorrido_m, 1), _decimal(c.aparece, 2), _decimal(c.desaparece, 2)]
            )
        return Response(
            # La marca inicial indica a Excel que el archivo está en UTF-8.
            texto.getvalue().encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="analisis_{numero}.csv"'},
        )

    @app.get("/api/analisis/{numero}/vehiculos/{vehiculo}")
    def recorrido(numero: int, vehiculo: int) -> list[PuntoRecorrido]:
        """El camino de un vehículo por la imagen y su velocidad en cada instante."""
        puntos = almacen.recorrido(numero, vehiculo)
        if not puntos:
            raise HTTPException(404, f"No existe el vehículo {vehiculo} en el análisis {numero}")
        return puntos

    @app.get("/api/analisis/{numero}/situacion")
    def situacion(numero: int, segundo: float) -> list[Situacion]:
        """Los vehículos que se ven en un instante, para elegir uno pulsando en el vídeo."""
        buscar(numero)
        return almacen.situacion(numero, segundo)

    @app.get("/api/analisis/{numero}/video")
    def video(numero: int) -> FileResponse:
        salida = buscar(numero).salida
        if salida is None or not Path(salida).is_file():
            raise HTTPException(404, "El vídeo de este análisis ya no está en su carpeta")
        return FileResponse(salida, media_type="video/mp4")

    @app.get("/api/videos")
    def disponibles() -> list[VideoDisponible]:
        """Los vídeos que se pueden analizar, con las escenas que les sirven."""
        lista = []
        conocidas = escenas()
        for nombre, ruta in videos().items():
            try:
                resolucion = medir_resolucion(ruta)
            except ErrorVideo:
                continue
            aptas = [n for n, (_, e) in conocidas.items() if e.resolucion == resolucion]
            # Primero la que se llama como el vídeo: casi siempre es la suya.
            aptas.sort(key=lambda n: n != ruta.stem)
            lista.append(VideoDisponible(nombre=nombre, resolucion=resolucion, escenas=aptas))
        return lista

    @app.get("/api/trabajo")
    def trabajo() -> Trabajo | None:
        """El análisis en marcha o el último que se lanzó desde que se abrió el programa."""
        return gestor.trabajo

    @app.post("/api/analisis", status_code=202)
    def iniciar(peticion: Peticion) -> Trabajo:
        # Se busca en la lista en vez de usar el nombre como ruta: así no se puede salir de la
        # carpeta de vídeos.
        origen = videos().get(peticion.video)
        elegida = escenas().get(peticion.escena)
        if origen is None:
            raise HTTPException(404, f"No existe el vídeo {peticion.video}")
        if elegida is None:
            raise HTTPException(404, f"No existe la escena {peticion.escena}")
        ruta_escena, escena = elegida
        # Cada análisis tiene su vídeo; si no, uno nuevo reemplazaría el de otro anterior.
        momento = datetime.now().strftime("%Y%m%d_%H%M%S")
        salida = rutas.salidas / f"{origen.stem}_{momento}.mp4"
        with turno:
            if directo and directo.activo:
                raise HTTPException(409, "Para antes la cámara en directo: usa la misma GPU")
            try:
                return gestor.iniciar(
                    peticion.video,
                    lambda avisar: procesar(origen, ruta_escena, salida, escena, avisar, almacen),
                )
            except Ocupado as error:
                raise HTTPException(409, "Ya hay un análisis en marcha") from error

    @app.delete("/api/trabajo", status_code=202)
    def cancelar() -> None:
        gestor.cancelar()

    @app.get("/api/camaras")
    def camaras() -> list[Camara]:
        """Las cámaras públicas de `camaras.toml`, con el autor y la licencia de cada una."""
        return list(cargar_camaras(rutas.camaras).values())

    @app.get("/api/directo")
    def ver_directo(visita: bool = True) -> SituacionDirecto | None:
        """El estado del directo, sus totales y los últimos vehículos.

        Con `visita=false` no cuenta como público: el directo se para igual si nadie lo mira.
        """
        return directo.situacion(visita) if directo else None

    @app.post("/api/directo", status_code=202)
    def empezar_directo(peticion: PeticionDirecto) -> SituacionDirecto:
        # Solo cámaras de la lista: así el panel no puede abrir direcciones cualesquiera.
        nonlocal directo
        camara = cargar_camaras(rutas.camaras).get(peticion.camara)
        if camara is None:
            raise HTTPException(404, f"No existe la cámara {peticion.camara}")
        if camara.escena not in escenas():
            raise HTTPException(404, f"Falta la escena {camara.escena} de esta cámara")
        with turno:
            if gestor.trabajo and gestor.trabajo.estado == "en_marcha":
                raise HTTPException(409, "Hay un análisis en marcha: espera a que termine")
            if directo and directo.activo:
                raise HTTPException(409, "Ya hay una cámara en directo")
            directo = Directo(camara, escenas()[camara.escena][1])
            return directo.situacion()

    @app.delete("/api/directo", status_code=202)
    def parar_directo() -> None:
        if directo:
            directo.parar()

    @app.get("/api/directo/video")
    def video_directo() -> StreamingResponse:
        """Las imágenes sin pixelar, una detrás de otra (MJPEG)."""
        sesion = directo
        if sesion is None or not sesion.activo:
            raise HTTPException(404, "No hay ninguna cámara en directo")

        async def imagenes() -> AsyncIterator[bytes]:
            ultima = 0
            while sesion.activo:
                numero, datos = sesion.imagen()
                if numero != ultima:
                    ultima = numero
                    yield b"--imagen\r\nContent-Type: image/jpeg\r\n\r\n" + datos + b"\r\n"
                await asyncio.sleep(0.02)

        return StreamingResponse(
            imagenes(), media_type="multipart/x-mixed-replace; boundary=imagen"
        )

    if rutas.web.is_dir():
        app.mount("/", StaticFiles(directory=rutas.web, html=True))
    return app

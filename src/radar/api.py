"""Sirve los análisis guardados y el panel web, solo en este ordenador."""

import csv
import io
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from radar.almacen import BASE_DATOS, Almacen, Analisis, CruceGuardado
from radar.config import ErrorEscena, Escena, cargar_escena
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


class Peticion(BaseModel):
    video: str
    escena: str


class VideoDisponible(BaseModel):
    nombre: str
    resolucion: tuple[int, int]
    # Solo las que tienen la misma resolución: con otra, las líneas caerían en otro sitio.
    escenas: list[str]


class Detalle(BaseModel):
    analisis: Analisis
    cruces: list[CruceGuardado]


Procesar = Callable[[Path, Path, Path, Escena, Avance, Almacen], int]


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

    @asynccontextmanager
    async def ciclo(_: FastAPI) -> AsyncIterator[None]:
        yield
        # Sin esto, al cerrar quedaría un vídeo a medias.
        gestor.cancelar(espera=10)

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
        return Detalle(analisis=buscar(numero), cruces=almacen.cruces(numero))

    @app.get("/api/analisis/{numero}/cruces.csv")
    def exportar(numero: int) -> Response:
        """Con punto y coma y coma decimal, para que Excel en español lo abra bien."""
        buscar(numero)
        texto = io.StringIO()
        tabla = csv.writer(texto, delimiter=";")
        tabla.writerow(
            ["segundo", "vehiculo", "tipo", "linea", "sentido", "carril", "velocidad_estimada_kmh"]
        )
        for c in almacen.cruces(numero):
            velocidad = "" if c.velocidad_kmh is None else f"{c.velocidad_kmh:.1f}"
            tabla.writerow(
                [
                    f"{c.segundo:.2f}".replace(".", ","),
                    c.vehiculo,
                    c.tipo,
                    c.linea,
                    c.sentido,
                    c.carril or "",
                    velocidad.replace(".", ","),
                ]
            )
        return Response(
            # La marca inicial indica a Excel que el archivo está en UTF-8.
            texto.getvalue().encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="analisis_{numero}.csv"'},
        )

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

    if rutas.web.is_dir():
        app.mount("/", StaticFiles(directory=rutas.web, html=True))
    return app

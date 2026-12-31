"""Lee vídeos fotograma a fotograma y los exporta con FFmpeg."""

import hashlib
import json
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from types import TracebackType
from typing import Self

import cv2
import numpy as np


class ErrorVideo(RuntimeError):
    """El vídeo no se puede leer o exportar."""


@dataclass(frozen=True)
class InfoVideo:
    ancho: int
    alto: int
    fps: Fraction
    fps_constantes: bool
    fotogramas: int | None


def _ejecutar(orden: list[str]) -> str:
    try:
        proceso = subprocess.run(
            orden, check=False, capture_output=True, encoding="utf-8", errors="replace"
        )
    except FileNotFoundError as error:
        raise ErrorVideo(f"No se encuentra {orden[0]}: instala FFmpeg") from error
    if proceso.returncode != 0:
        raise ErrorVideo(proceso.stderr.strip()[-500:] or f"{orden[0]} ha fallado")
    return proceso.stdout


def leer_info(ruta: Path) -> InfoVideo:
    if not ruta.is_file():
        raise ErrorVideo(f"No existe el vídeo: {ruta}")
    campos = "stream=width,height,r_frame_rate,avg_frame_rate,nb_frames"
    salida = _ejecutar(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", campos]
        + ["-of", "json", str(ruta)]
    )
    pistas = json.loads(salida).get("streams", [])
    if not pistas:
        raise ErrorVideo(f"El archivo no contiene vídeo: {ruta}")
    pista = pistas[0]
    try:
        nominal = Fraction(pista["r_frame_rate"])
        media = Fraction(pista["avg_frame_rate"])
    except (KeyError, ValueError, ZeroDivisionError) as error:
        raise ErrorVideo(f"El vídeo no indica sus FPS: {ruta}") from error
    if media <= 0:
        raise ErrorVideo(f"El vídeo no indica sus FPS: {ruta}")
    total = str(pista.get("nb_frames", ""))
    return InfoVideo(
        ancho=int(pista["width"]),
        alto=int(pista["height"]),
        fps=media,
        fps_constantes=abs(nominal - media) / media < Fraction(1, 1000),
        fotogramas=int(total) if total.isdigit() else None,
    )


def normalizar_video(ruta: Path, carpeta: Path) -> Path:
    """Devuelve un vídeo con FPS constantes; si ya los tiene, devuelve el original.

    Los móviles varían los FPS al grabar. Con ellos, el número de fotograma no indica
    el instante real y la velocidad calculada sería falsa.
    """
    info = leer_info(ruta)
    if info.fps_constantes:
        return ruta
    fps = max(1, round(info.fps))
    # La huella distingue dos vídeos con el mismo nombre en carpetas diferentes.
    huella = hashlib.sha256(str(ruta.resolve()).encode()).hexdigest()[:8]
    destino = carpeta / f"{ruta.stem}_{huella}_{fps}fps.mp4"
    if destino.exists() and destino.stat().st_mtime >= ruta.stat().st_mtime:
        return destino
    carpeta.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial.mp4")
    try:
        _ejecutar(
            ["ffmpeg", "-v", "error", "-y", "-i", str(ruta), "-vf", f"fps={fps}"]
            + ["-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac"]
            + [str(parcial)]
        )
        parcial.replace(destino)
    finally:
        parcial.unlink(missing_ok=True)
    return destino


def leer_fotogramas(ruta: Path) -> Iterator[np.ndarray]:
    """Entrega los fotogramas de uno en uno para no llenar la memoria."""
    captura = cv2.VideoCapture(str(ruta))
    try:
        if not captura.isOpened():
            raise ErrorVideo(f"No se puede abrir el vídeo: {ruta}")
        while True:
            correcto, fotograma = captura.read()
            if not correcto:
                return
            yield fotograma
    finally:
        captura.release()


def medir_emision(url: str) -> tuple[int, int]:
    """Ancho y alto de una emisión en directo."""
    salida = _ejecutar(
        ["ffprobe", "-v", "error", "-rw_timeout", "15000000", "-select_streams", "v:0"]
        + ["-show_entries", "stream=width,height", "-of", "json", url]
    )
    pistas = json.loads(salida).get("streams", [])
    if not pistas or not pistas[0].get("width"):
        raise ErrorVideo("La cámara no está emitiendo vídeo")
    return int(pistas[0]["width"]), int(pistas[0]["height"])


def medir_resolucion(ruta: Path) -> tuple[int, int]:
    """Ancho y alto con el giro de los móviles ya aplicado, que el archivo declara aparte."""
    fotogramas = leer_fotogramas(ruta)
    try:
        primero = next(fotogramas, None)
    finally:
        fotogramas.close()
    if primero is None:
        raise ErrorVideo(f"El vídeo no tiene fotogramas legibles: {ruta}")
    return primero.shape[1], primero.shape[0]


class EscritorVideo:
    """Envía los fotogramas a FFmpeg y crea un MP4 compatible con navegadores y móviles.

    Escribe en un archivo parcial y lo renombra al terminar: si algo falla, no queda un
    vídeo a medias ni se pierde el anterior.
    """

    def __init__(
        self, destino: Path, tamano: tuple[int, int], fps: Fraction, audio_de: Path | None = None
    ) -> None:
        self.destino = destino
        self._parcial = destino.with_suffix(".parcial.mp4")
        self._tamano = tamano
        destino.parent.mkdir(parents=True, exist_ok=True)
        ancho, alto = tamano
        orden = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24"]
        orden += ["-s", f"{ancho}x{alto}", "-r", str(fps), "-i", "pipe:0"]
        if audio_de is not None:
            # El «?» evita un error si el vídeo original no tiene sonido.
            orden += ["-i", str(audio_de), "-map", "0:v", "-map", "1:a?", "-c:a", "aac"]
            # Añade silencio si el sonido es más corto; -shortest corta al acabar el vídeo.
            orden += ["-af", "apad", "-shortest"]
        # H.264 exige medidas pares.
        orden += ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast"]
        orden += ["-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        orden += [str(self._parcial)]
        try:
            self._proceso = subprocess.Popen(orden, stdin=subprocess.PIPE)
        except FileNotFoundError as error:
            raise ErrorVideo("No se encuentra ffmpeg: instala FFmpeg") from error

    def escribir(self, fotograma: np.ndarray) -> None:
        alto, ancho = fotograma.shape[:2]
        if (ancho, alto) != self._tamano:
            raise ErrorVideo(f"Fotograma de {ancho}x{alto}; se esperaba {self._tamano}")
        try:
            self._proceso.stdin.write(np.ascontiguousarray(fotograma).data)
        except OSError as error:
            raise ErrorVideo("FFmpeg se ha cerrado mientras exportaba el vídeo") from error

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        error: BaseException | None,
        traza: TracebackType | None,
    ) -> None:
        try:
            self._proceso.stdin.close()
        except OSError:
            pass  # FFmpeg ya se había cerrado; su código de salida lo indica abajo.
        codigo = self._proceso.wait()
        try:
            if tipo is None:
                if codigo != 0:
                    raise ErrorVideo(f"FFmpeg no ha podido exportar el vídeo (código {codigo})")
                self._parcial.replace(self.destino)
        finally:
            self._parcial.unlink(missing_ok=True)

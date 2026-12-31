"""Lee y guarda imágenes, también en rutas con tildes o eñes.

En Windows, cv2.imread y cv2.imwrite fallan con esas rutas. Python sí las abre, así que
él se encarga del archivo y OpenCV solo de interpretar los bytes.
"""

from pathlib import Path

import cv2
import numpy as np


def leer_imagen(ruta: Path) -> np.ndarray:
    datos = np.frombuffer(ruta.read_bytes(), dtype=np.uint8)
    imagen = cv2.imdecode(datos, cv2.IMREAD_COLOR) if datos.size else None
    if imagen is None:
        raise ValueError(f"El archivo no es una imagen válida: {ruta}")
    return imagen


def guardar_imagen(ruta: Path, imagen: np.ndarray) -> None:
    correcto, datos = cv2.imencode(ruta.suffix, imagen)
    if not correcto:
        raise ValueError(f"No se puede codificar la imagen: {ruta}")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(datos.tobytes())

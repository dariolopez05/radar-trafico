"""Prepara una versión 9:16 para redes sin deformar la imagen."""

from dataclasses import dataclass, replace

import cv2
import numpy as np
import supervision as sv

from radar.config import Escena

RESOLUCION_VERTICAL = (1080, 1920)
# Las aplicaciones tapan la parte de arriba con sus botones.
MARGEN_SUPERIOR = 250
# En un móvil, las etiquetas normales no se leerían.
TAMANO_LETRA = 0.8


@dataclass(frozen=True)
class Encuadre:
    """La ventana del vídeo original que se amplía. Es fija: moverla marearía."""

    x: int
    y: int
    ancho: int
    alto: int

    @property
    def escala(self) -> tuple[float, float]:
        return RESOLUCION_VERTICAL[0] / self.ancho, RESOLUCION_VERTICAL[1] / self.alto

    def fotograma(self, imagen: np.ndarray) -> np.ndarray:
        recorte = imagen[self.y : self.y + self.alto, self.x : self.x + self.ancho]
        return cv2.resize(recorte, RESOLUCION_VERTICAL, interpolation=cv2.INTER_CUBIC)

    def detecciones(self, vehiculos: sv.Detections) -> sv.Detections:
        """Traslada los vehículos cuyo centro queda dentro.

        Se dibuja sobre la imagen ya ampliada para que las letras salgan nítidas.
        """
        centros = vehiculos.get_anchors_coordinates(sv.Position.CENTER)
        dentro = (np.abs(centros[:, 0] - self.x - self.ancho / 2) <= self.ancho / 2) & (
            np.abs(centros[:, 1] - self.y - self.alto / 2) <= self.alto / 2
        )
        visibles = vehiculos[dentro]
        ex, ey = self.escala
        mascaras = None
        if visibles.mask is not None:
            mascaras = np.zeros((len(visibles), *RESOLUCION_VERTICAL[::-1]), dtype=bool)
            for destino, mascara in zip(mascaras, visibles.mask, strict=True):
                recorte = mascara[self.y : self.y + self.alto, self.x : self.x + self.ancho]
                ampliada = cv2.resize(recorte.astype(np.float32), RESOLUCION_VERTICAL)
                destino[:] = ampliada > 0.5
        return sv.Detections(
            xyxy=(visibles.xyxy - np.array([self.x, self.y] * 2)) * np.array([ex, ey] * 2),
            mask=mascaras,
            class_id=visibles.class_id,
            tracker_id=visibles.tracker_id,
        )

    def escena(self, escena: Escena) -> Escena:
        """La misma escena en píxeles del vídeo vertical. Solo sirve para dibujarla."""

        def mover(punto: tuple[int, int]) -> tuple[int, int]:
            ex, ey = self.escala
            return round((punto[0] - self.x) * ex), round((punto[1] - self.y) * ey)

        return replace(
            escena,
            resolucion=RESOLUCION_VERTICAL,
            zona=tuple(map(mover, escena.zona)),
            lineas=tuple(
                replace(linea, inicio=mover(linea.inicio), fin=mover(linea.fin))
                for linea in escena.lineas
            ),
        )


def elegir_encuadre(resolucion: tuple[int, int], escena: Escena | None = None) -> Encuadre:
    """El recorte 9:16 más grande, centrado en la primera línea o, sin escena, en la imagen."""
    ancho, alto = resolucion
    centro_x, centro_y = ancho / 2, alto / 2
    if escena:
        linea = escena.lineas[0]
        centro_x = (linea.inicio[0] + linea.fin[0]) / 2
        centro_y = (linea.inicio[1] + linea.fin[1]) / 2
    recorte_ancho = min(ancho, round(alto * 9 / 16))
    recorte_alto = min(alto, round(ancho * 16 / 9))
    x = min(max(0, round(centro_x - recorte_ancho / 2)), ancho - recorte_ancho)
    y = min(max(0, round(centro_y - recorte_alto / 2)), alto - recorte_alto)
    return Encuadre(x, y, recorte_ancho, recorte_alto)

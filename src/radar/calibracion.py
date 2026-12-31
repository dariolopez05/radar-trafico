"""Convierte píxeles en metros sobre el plano de la calzada."""

import cv2
import numpy as np

from radar.config import Calibracion


class Calibrador:
    def __init__(self, calibracion: Calibracion) -> None:
        self.ancho_m, self.largo_m = calibracion.ancho_m, calibracion.largo_m
        self._imagen = np.array(calibracion.puntos_imagen, dtype=np.float32)
        # Mismo orden que en la imagen: lejos izquierda, lejos derecha, cerca derecha y cerca
        # izquierda. La distancia crece hacia la cámara, como la fila en una imagen.
        self._metros = np.array(
            [(0, 0), (self.ancho_m, 0), (self.ancho_m, self.largo_m), (0, self.largo_m)],
            dtype=np.float32,
        )
        self._homografia = cv2.getPerspectiveTransform(self._imagen, self._metros)

    def a_metros(self, puntos: np.ndarray) -> np.ndarray:
        """Recibe y devuelve una matriz de N filas y 2 columnas."""
        puntos = np.asarray(puntos, dtype=np.float64).reshape(-1, 1, 2)
        if not len(puntos):
            return np.empty((0, 2))
        return cv2.perspectiveTransform(puntos, self._homografia).reshape(-1, 2)

    def contiene(self, punto: tuple[float, float]) -> bool:
        """Fuera del tramo medido, la conversión es una extrapolación y no es de fiar."""
        x, y = punto
        return cv2.pointPolygonTest(self._imagen, (float(x), float(y)), False) >= 0

    def vista_cenital(self, fotograma: np.ndarray, pixeles_por_metro: int = 20) -> np.ndarray:
        """El tramo visto desde arriba. Si la calibración es buena, los carriles salen rectos,
        paralelos y con la misma anchura de principio a fin.
        """
        tamano = (round(self.ancho_m * pixeles_por_metro), round(self.largo_m * pixeles_por_metro))
        escala = np.diag([pixeles_por_metro, pixeles_por_metro, 1.0])
        return cv2.warpPerspective(fotograma, escala @ self._homografia, tamano)

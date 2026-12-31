"""Oculta cabezas, ocupantes y matrículas antes de dibujar o guardar nada."""

from dataclasses import dataclass

import cv2
import numpy as np
import supervision as sv

from radar.detector import PERSONA

# Por debajo de este ancho en píxeles no se distingue a nadie tras el cristal.
ANCHO_OCUPANTES_VISIBLES = 80


@dataclass(frozen=True)
class ZonaSensible:
    x1: int
    y1: int
    x2: int
    y2: int
    # Cuántos bloques caben a lo ancho: menos bloques ocultan más.
    bloques: int

    def cubierta_por(self, otra: "ZonaSensible") -> bool:
        """Indica si la otra zona tapa al menos la mitad de esta."""
        ancho = min(self.x2, otra.x2) - max(self.x1, otra.x1)
        alto = min(self.y2, otra.y2) - max(self.y1, otra.y1)
        area = (self.x2 - self.x1) * (self.y2 - self.y1)
        return ancho > 0 and alto > 0 and 2 * ancho * alto >= area


def _zonas_sensibles(
    caja: np.ndarray, clase: int, resolucion: tuple[int, int]
) -> list[ZonaSensible]:
    ancho, alto = resolucion
    x1, x2 = max(0, int(np.floor(caja[0]))), min(ancho, int(np.ceil(caja[2])))
    y1, y2 = float(caja[1]), float(caja[3])

    def zona(desde: float, hasta: float, bloques: int) -> ZonaSensible:
        arriba = max(0, int(np.floor(y1 + desde * (y2 - y1))))
        abajo = min(alto, int(np.ceil(y1 + hasta * (y2 - y1))))
        return ZonaSensible(x1, arriba, x2, abajo, bloques)

    if clase == PERSONA:
        return [zona(0, 0.35, 4)]
    # Una matrícula ocupa cerca de un cuarto del ancho: queda en dos o tres bloques.
    zonas = [zona(0.5, 1, 10)]
    if x2 - x1 >= ANCHO_OCUPANTES_VISIBLES:
        # Bloques más finos para que el vehículo se siga reconociendo.
        zonas.append(zona(0, 0.5, 16))
    return zonas


def _pixelar_zona(fotograma: np.ndarray, zona: ZonaSensible) -> None:
    recorte = fotograma[zona.y1 : zona.y2, zona.x1 : zona.x2]
    if recorte.size == 0:
        return
    alto, ancho = recorte.shape[:2]
    bloque = max(6, ancho // zona.bloques)
    pequeno = cv2.resize(
        recorte,
        (max(1, ancho // bloque), max(1, alto // bloque)),
        interpolation=cv2.INTER_AREA,
    )
    recorte[:] = cv2.resize(pequeno, (ancho, alto), interpolation=cv2.INTER_NEAREST)


class Pixelador:
    """Pixela cada zona y la mantiene unos fotogramas por si el modelo falla un instante."""

    def __init__(self, fotogramas_extra: int = 3) -> None:
        self._extra = fotogramas_extra
        self._recientes: list[list[ZonaSensible]] = []

    def aplicar(self, fotograma: np.ndarray, detecciones: sv.Detections) -> np.ndarray:
        """Modifica el fotograma recibido y lo devuelve."""
        resolucion = (fotograma.shape[1], fotograma.shape[0])
        actuales = [
            zona
            for caja, clase in zip(detecciones.xyxy, detecciones.class_id, strict=True)
            for zona in _zonas_sensibles(caja, int(clase), resolucion)
        ]
        # Una zona antigua solo hace falta si ninguna actual la cubre: su vehículo ha dejado
        # de detectarse. Rozar la zona de otro vehículo no cuenta.
        huerfanas = [
            zona
            for zonas in self._recientes
            for zona in zonas
            if not any(zona.cubierta_por(actual) for actual in actuales)
        ]
        for zona in [*huerfanas, *actuales]:
            _pixelar_zona(fotograma, zona)
        self._recientes = [*self._recientes, actuales][-self._extra :] if self._extra else []
        return fotograma

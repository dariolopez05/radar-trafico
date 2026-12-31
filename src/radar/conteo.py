"""Decide qué vehículos están en la calzada y cuáles cruzan cada línea."""

from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass

import cv2
import numpy as np
import supervision as sv

from radar.config import Linea, Punto

# Fotogramas seguidos al otro lado para dar el cruce por bueno. Evita que una caja que
# tiembla sobre la línea cuente varias veces.
FOTOGRAMAS_CONFIRMACION = 3


@dataclass(frozen=True)
class Cruce:
    fotograma: int
    identificador: int
    linea: str
    sentido: str


class ZonaCalzada:
    def __init__(self, puntos: Sequence[Punto]) -> None:
        self._contorno = np.array(puntos, dtype=np.float32)

    def filtrar(self, vehiculos: sv.Detections) -> sv.Detections:
        """Conserva los vehículos que apoyan en la zona, borde incluido."""
        apoyos = vehiculos.get_anchors_coordinates(sv.Position.BOTTOM_CENTER)
        dentro = [
            cv2.pointPolygonTest(self._contorno, (float(x), float(y)), False) >= 0
            for x, y in apoyos
        ]
        return vehiculos[np.array(dentro, dtype=bool)]


class Contador:
    def __init__(self, lineas: Sequence[Linea], fps: float) -> None:
        self.lineas = tuple(lineas)
        self.cruces: list[Cruce] = []
        self._tipos: dict[int, int] = {}
        self._pendientes: list[Cruce] = []
        self._detectores = [
            sv.LineZone(
                start=sv.Point(*linea.inicio),
                end=sv.Point(*linea.fin),
                triggering_anchors=(sv.Position.BOTTOM_CENTER,),
                minimum_crossing_threshold=FOTOGRAMAS_CONFIRMACION,
                # Más que el segundo que recuerda el seguidor, para no olvidar antes que él.
                max_absent_frames=max(30, round(fps * 1.5)),
            )
            for linea in self.lineas
        ]

    def actualizar(
        self, vehiculos: sv.Detections, fotograma: int, en_marcha: Collection[int] | None = None
    ) -> list[Cruce]:
        """Devuelve los cruces que se dan por buenos en este fotograma.

        Recibe todos los vehículos seguidos. El cruce de uno que aún no está en `en_marcha`
        queda pendiente hasta que se confirme que se mueve: así no se pierde al que aparece
        justo antes de la línea. Sin `en_marcha`, todos cuentan.

        Hay que llamarlo en todos los fotogramas, también en los que no hay vehículos.
        """
        for identificador, clase in zip(vehiculos.tracker_id, vehiculos.class_id, strict=True):
            self._tipos[int(identificador)] = int(clase)
        cruces = self._pendientes
        for linea, detector in zip(self.lineas, self._detectores, strict=True):
            for sentido, han_cruzado in zip(
                linea.sentidos, detector.trigger(vehiculos), strict=True
            ):
                cruces += [
                    Cruce(fotograma, int(identificador), linea.nombre, sentido)
                    for identificador in vehiculos.tracker_id[han_cruzado]
                ]
        if en_marcha is None:
            nuevos, self._pendientes = cruces, []
        else:
            nuevos = [c for c in cruces if c.identificador in en_marcha]
            self._pendientes = [c for c in cruces if c.identificador not in en_marcha]
        self.cruces += nuevos
        return nuevos

    def totales(self) -> dict[tuple[str, str], Counter[int]]:
        """Suma por línea y sentido, separada por tipo.

        Usa el último tipo conocido, no el del momento del cruce: con más fotogramas vistos
        es más fiable.
        """
        suma = {(linea.nombre, s): Counter() for linea in self.lineas for s in linea.sentidos}
        for cruce in self.cruces:
            suma[cruce.linea, cruce.sentido][self._tipos[cruce.identificador]] += 1
        return suma

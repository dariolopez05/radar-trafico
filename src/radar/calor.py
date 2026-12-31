"""Acumula por dónde circulan los vehículos y lo pinta sobre la calle."""

from collections.abc import Sequence
from typing import Literal

import cv2
import numpy as np
import supervision as sv

Medida = Literal["paso", "permanencia"]

# Visto en diagonal, la caja abarca también el largo del vehículo. Con una huella más ancha se
# solapan los carriles contiguos y lo más claro del mapa cae entre ambos, donde no circula nadie.
ANCHO_HUELLA = 0.2
# Tras este tiempo sin verse, el seguidor ya no reutiliza el ID.
SEGUNDOS_OLVIDO = 5
FOTOGRAMAS_FONDO = 25

# Un solo tono, de oscuro a claro: más claro es más. En BGR.
_RAMPA = ((20, 30, 90), (20, 90, 220), (60, 170, 255), (190, 235, 255))
_FONDO_PIE = (26, 26, 26)
_TEXTO = (235, 235, 235)


class MapaCalor:
    """Dos cuentas por casilla: cuántos vehículos distintos pasan y cuántos segundos la ocupan.

    Solo con la segunda, un coche parado taparía a todos los que circulan.
    """

    def __init__(self, resolucion: tuple[int, int], fps: float) -> None:
        ancho, alto = resolucion
        self._casilla = max(2, round(min(resolucion) / 150))
        forma = (-(-alto // self._casilla), -(-ancho // self._casilla))
        self.paso = np.zeros(forma, dtype=np.int32)
        self.permanencia = np.zeros(forma, dtype=np.float64)
        self._fps = fps
        self._visitadas: dict[int, np.ndarray] = {}
        self._ultimo: dict[int, tuple[int, tuple[int, int]]] = {}

    def acumular(self, vehiculos: sv.Detections, fotograma: int) -> None:
        apoyos = vehiculos.get_anchors_coordinates(sv.Position.BOTTOM_CENTER)
        for identificador, apoyo, caja in zip(
            vehiculos.tracker_id, apoyos, vehiculos.xyxy, strict=True
        ):
            id_ = int(identificador)
            punto = (int(apoyo[0] // self._casilla), int(apoyo[1] // self._casilla))
            grosor = max(1, round((caja[2] - caja[0]) * ANCHO_HUELLA / self._casilla))

            huella = self._trazo(punto, punto, grosor)
            self.permanencia[huella] += 1 / self._fps

            # Se une con la posición anterior: un coche rápido se saltaría casillas.
            _, anterior = self._ultimo.get(id_, (fotograma, punto))
            recorrida = self._trazo(anterior, punto, grosor)
            visitadas = self._visitadas.setdefault(id_, np.zeros(self.paso.shape, dtype=bool))
            self.paso[recorrida & ~visitadas] += 1
            visitadas |= recorrida
            self._ultimo[id_] = (fotograma, punto)
        self._olvidar(fotograma)

    def _trazo(self, desde: tuple[int, int], hasta: tuple[int, int], grosor: int) -> np.ndarray:
        lienzo = np.zeros(self.paso.shape, dtype=np.uint8)
        cv2.line(lienzo, desde, hasta, 1, grosor)
        return lienzo.astype(bool)

    def _olvidar(self, fotograma: int) -> None:
        limite = fotograma - SEGUNDOS_OLVIDO * self._fps
        for id_ in [i for i, (visto, _) in self._ultimo.items() if visto < limite]:
            del self._ultimo[id_], self._visitadas[id_]

    def exportar(self, fondo: np.ndarray, medida: Medida) -> np.ndarray:
        """Pinta el mapa sobre `fondo`, que debe tener la resolución del vídeo."""
        alto, ancho = fondo.shape[:2]
        valores = getattr(self, medida).astype(np.float32)
        maximo = float(valores.max())
        # Se amplía la rejilla entera y se recorta: el vídeo puede no ser múltiplo de la casilla.
        ampliado = cv2.resize(
            valores, None, fx=self._casilla, fy=self._casilla, interpolation=cv2.INTER_LINEAR
        )[:alto, :ancho]
        nivel = ampliado / maximo if maximo else ampliado

        gris = cv2.cvtColor(cv2.cvtColor(fondo, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR) * 0.55
        # Lo que nadie pisa queda sin pintar; el resto se ve aunque sea poco.
        opacidad = np.clip(nivel * 12, 0, 1)[..., None] * 0.85
        imagen = (gris * (1 - opacidad) + _colorear(nivel) * opacidad).astype(np.uint8)
        titulo, tope = {
            "paso": ("Vehículos distintos que pasan por cada punto", f"{maximo:.0f}"),
            "permanencia": ("Tiempo total con un vehículo encima", _duracion(maximo)),
        }[medida]
        return np.vstack([imagen, _pie(ancho, min(alto, ancho), titulo, tope)])


def _colorear(nivel: np.ndarray) -> np.ndarray:
    posiciones = np.linspace(0, 1, len(_RAMPA))
    return np.stack([np.interp(nivel, posiciones, canal) for canal in zip(*_RAMPA)], axis=-1)


def _duracion(segundos: float) -> str:
    return f"{segundos:.1f} s" if segundos < 60 else f"{segundos / 60:.1f} min"


def _pie(ancho: int, lado: int, titulo: str, tope: str) -> np.ndarray:
    """La leyenda va debajo para no tapar la calle."""
    unidad = lado / 1080
    letra, escala, trazo = cv2.FONT_HERSHEY_SIMPLEX, 0.9 * unidad, max(1, round(2 * unidad))
    pie = np.full((round(130 * unidad), ancho, 3), _FONDO_PIE, dtype=np.uint8)
    margen, abajo = round(24 * unidad), round(104 * unidad)
    cv2.putText(pie, titulo, (margen, round(46 * unidad)), letra, escala, _TEXTO, trazo, 16)
    cv2.putText(pie, "0", (margen, abajo), letra, escala, _TEXTO, trazo, 16)
    inicio, largo = margen + round(36 * unidad), round(460 * unidad)
    barra = _colorear(np.linspace(0, 1, largo))[None].astype(np.uint8)
    pie[round(78 * unidad) : abajo, inicio : inicio + largo] = barra
    cv2.putText(
        pie, tope, (inicio + largo + margen, abajo), letra, escala, _TEXTO, trazo, cv2.LINE_AA
    )
    return pie


def fondo_sin_trafico(fotogramas: Sequence[np.ndarray]) -> np.ndarray:
    """La mediana de fotogramas separados borra lo que se mueve y deja la calle vacía."""
    # Ordenar en vez de np.median evita pasar a decimales, que ocupa ocho veces más memoria.
    return np.sort(np.stack(fotogramas), axis=0)[len(fotogramas) // 2]

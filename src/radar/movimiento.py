"""Descarta lo que nunca se mueve: señales, sombras y vehículos aparcados."""

from collections import deque

import numpy as np
import supervision as sv

# Avance mínimo respecto al tamaño del vehículo. En el vídeo de prueba, los objetos fijos no
# pasan de 0,05 y todos los vehículos en marcha superan 0,10.
AVANCE_MINIMO = 0.1
# Un vehículo que viene de frente a una cámara baja crece, pero apenas se desplaza.
CRECIMIENTO_MINIMO = 1.3
# La mediana de varias cajas elimina el temblor de la detección.
CAJAS_POR_MEDIANA = 5


class _Recorrido:
    def __init__(self) -> None:
        self._cajas: deque[np.ndarray] = deque(maxlen=CAJAS_POR_MEDIANA)
        self._origen: np.ndarray | None = None
        self.en_marcha = False

    def anadir(self, caja: np.ndarray) -> None:
        if self.en_marcha:
            return
        self._cajas.append(caja)
        if len(self._cajas) < CAJAS_POR_MEDIANA:
            return
        actual = np.median(self._cajas, axis=0)
        if self._origen is None:
            self._origen = actual
            return
        self.en_marcha = _ha_avanzado(self._origen, actual) or _ha_crecido(self._origen, actual)


def _ha_avanzado(origen: np.ndarray, actual: np.ndarray) -> bool:
    """Exige que los lados opuestos avancen en el mismo sentido.

    Si solo se mueve uno, el objeto está medio tapado o la caja tiembla.
    """
    izquierda, arriba, derecha, abajo = actual - origen

    def comun(a: float, b: float) -> float:
        return min(abs(a), abs(b)) if a * b > 0 else 0.0

    tamano = np.sqrt(np.prod(origen[2:] - origen[:2]))
    avance = np.hypot(comun(izquierda, derecha), comun(arriba, abajo))
    return bool(avance > AVANCE_MINIMO * tamano)


def _ha_crecido(origen: np.ndarray, actual: np.ndarray) -> bool:
    """Encoger no cuenta: también encoge un objeto fijo del que solo se detecta una parte."""
    proporcion = (actual[2:] - actual[:2]) / (origen[2:] - origen[:2])
    return bool(np.all(proporcion > CRECIMIENTO_MINIMO))


class FiltroInmoviles:
    """Deja pasar un vehículo cuando se ha movido, y desde entonces siempre.

    Así no desaparece al pararse en un semáforo. A cambio, uno que ya estaba parado al
    empezar el vídeo no aparece hasta que arranca.
    """

    def __init__(self) -> None:
        self._recorridos: dict[int, _Recorrido] = {}

    def filtrar(self, vehiculos: sv.Detections) -> sv.Detections:
        en_marcha = []
        for identificador, caja in zip(vehiculos.tracker_id, vehiculos.xyxy, strict=True):
            recorrido = self._recorridos.setdefault(int(identificador), _Recorrido())
            recorrido.anadir(caja)
            en_marcha.append(recorrido.en_marcha)
        return vehiculos[np.array(en_marcha, dtype=bool)]

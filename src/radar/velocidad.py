"""Estima los km/h de cada vehículo a partir de su recorrido en metros."""

from collections import defaultdict, deque
from statistics import median

import numpy as np

from radar.calibracion import Calibrador

# Se ajusta una recta al último segundo: menos tiembla demasiado y más tarda en notar un frenazo.
VENTANA_S = 1.0
# Con menos recorrido, el temblor de la caja pesa más que el avance.
RECORRIDO_MINIMO_S = 0.5
POSICIONES_MINIMAS = 5
# Si las posiciones se apartan más de esto de una marcha uniforme, la caja ha saltado
# (por ejemplo, de la cabina al remolque) y la velocidad no es de fiar.
DESVIACION_MAXIMA_M = 1.0


class EstimadorVelocidad:
    def __init__(self, calibrador: Calibrador, fps: float) -> None:
        self._calibrador = calibrador
        self._fps = fps
        self._recorridos: dict[int, deque[tuple[float, float, float]]] = defaultdict(deque)
        self._medidas: dict[int, list[float]] = defaultdict(list)

    def actualizar(
        self, identificador: int, punto: tuple[float, float], fotograma: int
    ) -> float | None:
        """Devuelve los km/h, o None si todavía no hay una medida fiable.

        `punto` es donde el vehículo apoya en la calzada, en píxeles. `fotograma` es el índice
        real en el vídeo: si el vehículo deja de verse un instante, el tiempo sigue contando.
        """
        if not self._calibrador.contiene(punto):
            return None
        segundo = fotograma / self._fps
        x, y = self._calibrador.a_metros(np.array([punto]))[0]
        recorrido = self._recorridos[identificador]
        recorrido.append((segundo, float(x), float(y)))
        # La tolerancia evita que el redondeo decida si entra el fotograma del límite.
        while segundo - recorrido[0][0] > VENTANA_S + 1e-6:
            recorrido.popleft()
        velocidad = _ajustar(np.array(recorrido))
        if velocidad is not None:
            self._medidas[identificador].append(velocidad)
        return velocidad

    def medianas(self) -> dict[int, float]:
        """Una velocidad por vehículo: la mediana de todas sus medidas."""
        return {identificador: median(v) for identificador, v in self._medidas.items()}


def perfil_velocidad(recorrido: np.ndarray) -> list[float | None]:
    """Los km/h en cada posición, con el mismo cálculo que durante el análisis.

    Cada fila es (segundo, x, y), con las posiciones en metros y por orden de tiempo.
    """
    segundos = recorrido[:, 0]
    inicios = np.searchsorted(segundos, segundos - VENTANA_S - 1e-6)
    return [_ajustar(recorrido[inicio : i + 1]) for i, inicio in enumerate(inicios)]


def _ajustar(recorrido: np.ndarray) -> float | None:
    """Ajusta una recta a las posiciones; su pendiente son los metros por segundo."""
    tiempo, posiciones = recorrido[:, 0], recorrido[:, 1:]
    if len(tiempo) < POSICIONES_MINIMAS or tiempo[-1] - tiempo[0] < RECORRIDO_MINIMO_S - 1e-6:
        return None
    t = tiempo - tiempo.mean()
    centradas = posiciones - posiciones.mean(axis=0)
    pendiente = t @ centradas / (t @ t)
    desviacion = np.sqrt(((centradas - t[:, None] * pendiente) ** 2).sum(axis=1).mean())
    if desviacion > DESVIACION_MAXIMA_M:
        return None
    return float(np.hypot(*pendiente)) * 3.6

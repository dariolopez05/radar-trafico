"""Deduce los carriles a partir de por dónde pasan los vehículos."""

from collections.abc import Collection, Sequence

import numpy as np

# Con menos vehículos no se distingue un carril de una casualidad.
VEHICULOS_MINIMOS = 10
# Suaviza las diferencias entre conductores sin mezclar carriles, que miden unos 3,5 m.
SUAVIZADO_M = 0.5
# Un carril con menos tráfico que esto, respecto al más usado, se toma por cambios de carril.
USO_MINIMO = 0.1
# Con poco tráfico, uno solo cambiando de carril superaría la proporción anterior: hace falta el
# peso de al menos dos vehículos juntos.
PESO_MINIMO = 2.0
# Entre dos carriles la densidad tiene que bajar a menos de esta parte del menos usado.
VALLE_MAXIMO = 0.7
_PASO_M = 0.05


def separar_carriles(posiciones: Collection[float]) -> list[float] | None:
    """Recibe la posición a lo ancho de cada vehículo y devuelve los metros donde acaba cada carril.

    Con un solo carril la lista está vacía. Sin datos suficientes devuelve None.
    """
    if len(posiciones) < VEHICULOS_MINIMOS:
        return None
    x = np.array(list(posiciones), dtype=float)
    margen = 3 * SUAVIZADO_M
    rejilla = np.arange(x.min() - margen, x.max() + margen, _PASO_M)
    densidad = np.zeros_like(rejilla)
    for valor in x:
        densidad += np.exp(-0.5 * ((rejilla - valor) / SUAVIZADO_M) ** 2)

    interior = densidad[1:-1]
    picos = np.flatnonzero((interior > densidad[:-2]) & (interior >= densidad[2:])) + 1
    minimo = max(PESO_MINIMO, USO_MINIMO * densidad.max())
    picos = [int(p) for p in picos if densidad[p] >= minimo]
    if not picos:
        return None
    limites: list[float] = []
    anterior = picos[0]
    for pico in picos[1:]:
        valle = anterior + int(np.argmin(densidad[anterior : pico + 1]))
        if densidad[valle] < VALLE_MAXIMO * min(densidad[anterior], densidad[pico]):
            limites.append(float(rejilla[valle]))
            anterior = pico
        elif densidad[pico] > densidad[anterior]:
            # Dos cimas sin separación clara son el mismo carril: se queda la más alta.
            anterior = pico
    return limites


def carril_de(posicion: float, limites: Sequence[float]) -> int:
    """El 1 es el de la izquierda de la imagen."""
    return 1 + int(np.searchsorted(limites, posicion))

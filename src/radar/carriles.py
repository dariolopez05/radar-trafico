"""Deduce los carriles a partir de por dónde pasan los vehículos."""

from collections.abc import Mapping

import numpy as np

# Con menos vehículos no se distingue un carril de una casualidad.
VEHICULOS_MINIMOS = 10
# Suaviza las diferencias entre conductores sin mezclar carriles, que miden unos 3,5 m.
SUAVIZADO_M = 0.5
# Un carril con menos tráfico que esto, respecto al más usado, se toma por cambios de carril.
USO_MINIMO = 0.1
# Entre dos carriles la densidad tiene que bajar a menos de esta parte del menos usado.
VALLE_MAXIMO = 0.7
_PASO_M = 0.05


def asignar_carriles(posiciones: Mapping[int, float]) -> dict[int, int]:
    """Recibe la posición a lo ancho de cada vehículo, en metros, y devuelve su carril.

    El 1 es el de la izquierda de la imagen. Sin datos suficientes devuelve un diccionario vacío.
    """
    if len(posiciones) < VEHICULOS_MINIMOS:
        return {}
    x = np.array(list(posiciones.values()), dtype=float)
    margen = 3 * SUAVIZADO_M
    rejilla = np.arange(x.min() - margen, x.max() + margen, _PASO_M)
    densidad = np.zeros_like(rejilla)
    for valor in x:
        densidad += np.exp(-0.5 * ((rejilla - valor) / SUAVIZADO_M) ** 2)

    interior = densidad[1:-1]
    picos = np.flatnonzero((interior > densidad[:-2]) & (interior >= densidad[2:])) + 1
    picos = [int(p) for p in picos if densidad[p] >= USO_MINIMO * densidad.max()]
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
    return {
        identificador: 1 + int(np.searchsorted(limites, valor))
        for identificador, valor in posiciones.items()
    }

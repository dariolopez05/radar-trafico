"""Mide a cuántos fotogramas por segundo trabaja cada modelo en este equipo."""

import gc
import time
from dataclasses import dataclass

import numpy as np

from radar.detector import Detector, Tamano


@dataclass(frozen=True)
class Rendimiento:
    tamano: Tamano
    fps: float
    ms_mediana: float
    ms_p95: float
    memoria_mb: float
    detectados: int


def medir_rendimiento(
    tamano: Tamano, fotograma: np.ndarray, repeticiones: int = 100
) -> Rendimiento:
    import torch

    # Libera el modelo medido antes; si no, su memoria se sumaría a la de este.
    gc.collect()
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    memoria_previa = torch.cuda.memory_allocated()
    detector = Detector(tamano)
    # Las primeras pasadas son lentas porque la GPU aún se está preparando.
    for _ in range(15):
        detecciones = detector.detectar(fotograma)
    tiempos = []
    for _ in range(repeticiones):
        inicio = time.perf_counter()
        detecciones = detector.detectar(fotograma)
        tiempos.append((time.perf_counter() - inicio) * 1000)
    mediana = float(np.median(tiempos))
    return Rendimiento(
        tamano=tamano,
        fps=1000 / mediana,
        ms_mediana=mediana,
        ms_p95=float(np.percentile(tiempos, 95)),
        memoria_mb=(torch.cuda.max_memory_allocated() - memoria_previa) / 1024**2,
        detectados=len(detecciones),
    )

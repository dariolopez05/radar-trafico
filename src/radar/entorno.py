"""Comprueba que el equipo puede ejecutar el proyecto."""

import importlib
import time
from dataclasses import dataclass

LIBRERIAS = ("numpy", "scipy", "cv2", "torch", "torchvision", "supervision", "trackers", "rfdetr")


@dataclass(frozen=True)
class Comprobacion:
    nombre: str
    correcto: bool
    detalle: str


def comprobar_libreria(nombre: str) -> Comprobacion:
    """Importa una librería y ejecuta su carga real, que es donde Windows puede bloquearla."""
    inicio = time.perf_counter()
    try:
        modulo = importlib.import_module(nombre)
    except (ImportError, OSError) as error:
        return Comprobacion(nombre, False, f"{type(error).__name__}: {error}")
    version = getattr(modulo, "__version__", "sin versión")
    return Comprobacion(nombre, True, f"{version} ({time.perf_counter() - inicio:.1f} s)")


def comprobar_gpu() -> Comprobacion:
    """Hace un cálculo en la GPU: que aparezca en la lista no garantiza que funcione."""
    try:
        import torch

        if not torch.cuda.is_available():
            return Comprobacion("GPU", False, "PyTorch no encuentra una GPU con CUDA")
        matriz = torch.ones(1000, 1000, device="cuda")
        correcto = float((matriz @ matriz)[0, 0]) == 1000.0
        memoria = torch.cuda.get_device_properties(0).total_memory / 1024**3
        return Comprobacion("GPU", correcto, f"{torch.cuda.get_device_name(0)}, {memoria:.0f} GB")
    except (ImportError, OSError, RuntimeError) as error:
        return Comprobacion("GPU", False, f"{type(error).__name__}: {error}")


def comprobar_entorno() -> list[Comprobacion]:
    return [*(comprobar_libreria(nombre) for nombre in LIBRERIAS), comprobar_gpu()]

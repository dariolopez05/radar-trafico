"""Encuentra vehículos y personas en un fotograma con RF-DETR-Seg."""

import os
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
import supervision as sv

Tamano = Literal["nano", "small", "medium"]

PERSONA = 1
VEHICULOS = {2: "bicicleta", 3: "coche", 4: "moto", 6: "autobús", 8: "camión"}
CLASES = {PERSONA: "persona", **VEHICULOS}

CARPETA_MODELOS = Path("datos/modelos")

# El modelo reduce cada fotograma a un cuadrado de este lado. Con su valor de fábrica (432 en
# medium) un coche lejano queda en unos 10 píxeles y dos coches juntos se funden en uno.
RESOLUCION = 768


class Detector:
    def __init__(self, tamano: Tamano = "medium", confianza: float = 0.4) -> None:
        # rfdetr lee RF_HOME para decidir dónde guarda los pesos descargados.
        os.environ.setdefault("RF_HOME", str(CARPETA_MODELOS.resolve()))
        import torch
        from rfdetr import RFDETRSegMedium, RFDETRSegNano, RFDETRSegSmall

        clases_modelo = {
            "nano": RFDETRSegNano,
            "small": RFDETRSegSmall,
            "medium": RFDETRSegMedium,
        }
        self.confianza = confianza
        # Media precisión (fp16): la mitad de memoria y más rápido en la GPU.
        self._modelo = clases_modelo[tamano](device="cuda", resolution=RESOLUCION).inference(
            dtype=torch.float16, compile_backend="torchscript"
        )

    def detectar(self, fotograma: np.ndarray) -> sv.Detections:
        """Recibe un fotograma BGR de OpenCV y devuelve solo personas y vehículos."""
        rgb = cv2.cvtColor(fotograma, cv2.COLOR_BGR2RGB)
        detecciones = self._modelo.predict(
            rgb, threshold=self.confianza, include_source_image=False
        )
        return detecciones[np.isin(detecciones.class_id, list(CLASES))]

from argparse import Namespace
from dataclasses import replace
from pathlib import Path

import numpy as np

from radar.cli import _escena
from radar.config import Calibracion, Escena, Linea, cargar_escena, guardar_escena


def test_volver_a_marcar_una_escena_conserva_sus_medidas(tmp_path, monkeypatch):
    escena = Escena(
        "calle",
        (640, 480),
        ((0, 0), (640, 0), (640, 480), (0, 480)),
        (Linea("principal", (0, 200), (640, 200), ("sube", "baja")),),
        Calibracion(((100, 100), (500, 100), (600, 400), (50, 400)), 12.0, 30.0),
        80,
    )
    ruta = tmp_path / "calle.toml"
    guardar_escena(escena, ruta)
    marcada = replace(escena, calibracion=None, limite_kmh=None)
    monkeypatch.setattr("radar.editor.elegir_puntos", lambda *_: marcada)
    monkeypatch.setattr(
        "radar.video.leer_fotogramas", lambda _: iter([np.zeros((480, 640, 3), np.uint8)])
    )
    _escena(Namespace(video=Path("calle.mp4"), salida=ruta, sobrescribir=True))
    assert cargar_escena(ruta) == escena

import subprocess
from fractions import Fraction

import numpy as np
import pytest

from radar.video import (
    ErrorVideo,
    EscritorVideo,
    leer_fotogramas,
    leer_info,
    medir_resolucion,
    normalizar_video,
)

FPS = Fraction(30000, 1001)


def crear(ruta, fotogramas=12, tamano=(64, 48)):
    with EscritorVideo(ruta, tamano, FPS) as escritor:
        for i in range(fotogramas):
            escritor.escribir(np.full((tamano[1], tamano[0], 3), i * 10, dtype=np.uint8))


def test_exporta_y_lee_lo_mismo(tmp_path):
    ruta = tmp_path / "año" / "prueba.mp4"
    crear(ruta)
    info = leer_info(ruta)
    assert (info.ancho, info.alto, info.fps, info.fotogramas) == (64, 48, FPS, 12)
    assert info.fps_constantes
    leidos = list(leer_fotogramas(ruta))
    assert len(leidos) == 12
    assert abs(float(leidos[10].mean()) - 100) < 5


def test_medidas_impares(tmp_path):
    ruta = tmp_path / "impar.mp4"
    crear(ruta, tamano=(65, 49))
    info = leer_info(ruta)
    assert (info.ancho, info.alto) == (66, 50)


def test_un_fallo_no_deja_restos_ni_borra_el_anterior(tmp_path):
    ruta = tmp_path / "prueba.mp4"
    crear(ruta)
    antes = ruta.read_bytes()
    with pytest.raises(ZeroDivisionError), EscritorVideo(ruta, (64, 48), FPS) as escritor:
        escritor.escribir(np.zeros((48, 64, 3), dtype=np.uint8))
        raise ZeroDivisionError
    assert ruta.read_bytes() == antes
    assert [r.name for r in tmp_path.iterdir()] == ["prueba.mp4"]


def test_normalizar_no_toca_un_video_constante(tmp_path):
    ruta = tmp_path / "prueba.mp4"
    crear(ruta)
    assert normalizar_video(ruta, tmp_path / "normalizados") == ruta


def test_normalizar_un_video_de_fps_variables(tmp_path):
    ruta = tmp_path / "variable.mp4"
    # Un segundo a 30 fps y otro a 10: lo que haría un móvil con poca luz.
    filtro = "testsrc=s=64x48:r=30:d=2,select='lt(t,1)+not(mod(n,3))'"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", filtro, "-fps_mode", "vfr", str(ruta)],
        check=True,
    )
    assert not leer_info(ruta).fps_constantes
    destino = normalizar_video(ruta, tmp_path / "normalizados")
    info = leer_info(destino)
    assert info.fps_constantes
    # Lo importante es que conserve la duración: si cambiase, la velocidad saldría mal.
    assert abs(info.fotogramas / float(info.fps) - 2) < 0.15


@pytest.mark.parametrize("contenido", [None, b"no soy un video"])
def test_archivo_no_valido(tmp_path, contenido):
    ruta = tmp_path / "malo.mp4"
    if contenido is not None:
        ruta.write_bytes(contenido)
    with pytest.raises(ErrorVideo):
        leer_info(ruta)


def test_audio_mas_corto_no_recorta_el_video(tmp_path):
    fuente = tmp_path / "fuente.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=64x48:r=25:d=4"]
        + ["-f", "lavfi", "-i", "sine=d=1", str(fuente)],
        check=True,
    )
    salida = tmp_path / "salida.mp4"
    imagen = np.random.default_rng(0).integers(0, 255, (480, 640, 3), dtype=np.uint8)
    with EscritorVideo(salida, (640, 480), Fraction(25), fuente) as escritor:
        for _ in range(100):
            escritor.escribir(imagen)
    assert leer_info(salida).fotogramas == 100


def test_pedir_audio_de_un_video_mudo(tmp_path):
    mudo = tmp_path / "mudo.mp4"
    crear(mudo)
    salida = tmp_path / "salida.mp4"
    with EscritorVideo(salida, (64, 48), FPS, mudo) as escritor:
        for _ in range(12):
            escritor.escribir(np.zeros((48, 64, 3), dtype=np.uint8))
    assert leer_info(salida).fotogramas == 12


def test_mismo_nombre_en_carpetas_distintas(tmp_path):
    destinos = set()
    for carpeta, duracion in (("lunes", 2), ("martes", 4)):
        ruta = tmp_path / carpeta / "calle.mp4"
        ruta.parent.mkdir()
        filtro = f"testsrc=s=64x48:r=30:d={duracion},select='lt(t,1)+not(mod(n,3))'"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", filtro, "-fps_mode", "vfr", str(ruta)],
            check=True,
        )
        destinos.add(normalizar_video(ruta, tmp_path / "normalizados"))
    assert len(destinos) == 2


def test_mide_los_videos_del_movil_ya_girados(tmp_path):
    crear(tmp_path / "tumbado.mp4")
    girado = tmp_path / "girado.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-display_rotation", "90", "-i", str(tmp_path / "tumbado.mp4")]
        + ["-c", "copy", str(girado)],
        check=True,
    )
    assert medir_resolucion(tmp_path / "tumbado.mp4") == (64, 48)
    assert medir_resolucion(girado) == (48, 64)

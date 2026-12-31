import numpy as np
import pytest

from radar.imagenes import guardar_imagen, leer_imagen


def test_ruta_con_tildes_y_enes(tmp_path):
    imagen = np.full((20, 30, 3), 120, dtype=np.uint8)
    ruta = tmp_path / "año" / "camión.png"
    guardar_imagen(ruta, imagen)
    assert np.array_equal(leer_imagen(ruta), imagen)


@pytest.mark.parametrize("contenido", [b"", b"esto no es una imagen"])
def test_archivo_no_valido(tmp_path, contenido):
    ruta = tmp_path / "falsa.jpg"
    ruta.write_bytes(contenido)
    with pytest.raises(ValueError):
        leer_imagen(ruta)

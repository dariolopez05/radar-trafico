import numpy as np
import pytest
import supervision as sv

from radar.calor import MapaCalor, fondo_sin_trafico

FPS = 10


def vehiculo(x, y, id_=1, ancho=20):
    """Una caja que apoya en (x, y)."""
    return sv.Detections(
        xyxy=np.array([[x - ancho / 2, y - 15, x + ancho / 2, y]], dtype=float),
        class_id=np.array([3]),
        tracker_id=np.array([id_]),
    )


@pytest.fixture
def mapa():
    return MapaCalor((300, 300), FPS)


def casilla(x, y):
    return y // 2, x // 2


def test_un_coche_parado_cuenta_una_vez_y_suma_tiempo(mapa):
    for n in range(50):
        mapa.acumular(vehiculo(100, 100), n)
    assert mapa.paso.max() == 1
    assert mapa.permanencia[casilla(100, 100)] == pytest.approx(5)


def test_cada_vehiculo_distinto_suma_un_paso(mapa):
    for id_ in range(4):
        for n in range(3):
            mapa.acumular(vehiculo(50 + 40 * n, 100, id_), n)
    assert mapa.paso[casilla(90, 100)] == 4
    assert mapa.paso[casilla(90, 200)] == 0


def test_un_coche_rapido_no_deja_huecos(mapa):
    mapa.acumular(vehiculo(20, 100), 0)
    mapa.acumular(vehiculo(280, 100), 1)
    fila = mapa.paso[casilla(0, 100)[0], 10:140]
    assert fila.tolist() == [1] * 130


def test_volver_a_pasar_no_cuenta_dos_veces(mapa):
    for n, x in enumerate([50, 100, 50, 100]):
        mapa.acumular(vehiculo(x, 100), n)
    assert mapa.paso.max() == 1


def test_olvida_los_vehiculos_que_ya_se_fueron(mapa):
    mapa.acumular(vehiculo(50, 100), 0)
    mapa.acumular(vehiculo(50, 100, id_=2), 51)
    assert set(mapa._visitadas) == {2}


@pytest.mark.parametrize("medida", ["paso", "permanencia"])
def test_solo_pinta_por_donde_se_pasa(medida):
    # Medidas impares: la última casilla queda cortada.
    mapa = MapaCalor((299, 301), FPS)
    fondo = np.full((301, 299, 3), 100, np.uint8)
    mapa.acumular(vehiculo(100, 100), 0)
    imagen = mapa.exportar(fondo, medida)
    assert imagen.shape[0] > 301 and imagen.shape[1] == 299
    assert np.ptp(imagen[250, 250]) == 0
    assert imagen[100, 100, 2] > imagen[100, 100, 0]


def test_un_mapa_vacio_se_puede_exportar(mapa):
    imagen = mapa.exportar(np.full((300, 300, 3), 100, np.uint8), "paso")
    assert np.ptp(imagen[:300], axis=2).max() == 0


def test_el_fondo_borra_lo_que_se_mueve():
    fotogramas = [np.full((20, 50, 3), 90, np.uint8) for _ in range(5)]
    for n, fotograma in enumerate(fotogramas):
        fotograma[:, n * 10 : n * 10 + 10] = 255
    assert (fondo_sin_trafico(fotogramas) == 90).all()

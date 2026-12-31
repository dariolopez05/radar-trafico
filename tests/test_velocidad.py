import math

import cv2
import numpy as np
import pytest

from radar.calibracion import Calibrador
from radar.config import Calibracion
from radar.velocidad import EstimadorVelocidad

FPS = 25
CALIBRACION = Calibracion(((300, 200), (500, 200), (780, 580), (20, 580)), 10.5, 40)


@pytest.fixture
def calibrador():
    return Calibrador(CALIBRACION)


def a_pixeles(metros):
    """El camino inverso, calculado aparte para no probar el código consigo mismo."""
    a, l = CALIBRACION.ancho_m, CALIBRACION.largo_m
    esquinas = np.array([(0, 0), (a, 0), (a, l), (0, l)], np.float32)
    matriz, _ = cv2.findHomography(esquinas, np.array(CALIBRACION.puntos_imagen, np.float32))
    x, y, w = matriz @ (*metros, 1)
    return x / w, y / w


def recorrer(estimador, kmh, fotogramas, inicio=(5, 1), rumbo=(0, 1), ruido=0.0, id_=1):
    azar = np.random.default_rng(0)
    lecturas = []
    for n in fotogramas:
        avance = kmh / 3.6 * n / FPS
        x, y = a_pixeles((inicio[0] + rumbo[0] * avance, inicio[1] + rumbo[1] * avance))
        dx, dy = azar.normal(0, ruido, 2) if ruido else (0, 0)
        lecturas.append(estimador.actualizar(id_, (x + dx, y + dy), n))
    return lecturas


def test_las_esquinas_dan_las_medidas_reales(calibrador):
    metros = calibrador.a_metros(np.array(CALIBRACION.puntos_imagen))
    assert metros == pytest.approx(np.array([(0, 0), (10.5, 0), (10.5, 40), (0, 40)]), abs=1e-3)
    assert calibrador.a_metros(np.empty((0, 2))).shape == (0, 2)


def test_vista_cenital_conserva_las_proporciones(calibrador):
    fotograma = np.zeros((600, 800, 3), np.uint8)
    cv2.circle(fotograma, tuple(round(v) for v in a_pixeles((5, 20))), 4, (255, 255, 255), -1)
    vista = calibrador.vista_cenital(fotograma, pixeles_por_metro=10)
    assert vista.shape == (400, 105, 3)
    filas, columnas = np.nonzero(vista[..., 0] > 128)
    assert (columnas.mean() / 10, filas.mean() / 10) == pytest.approx((5, 20), abs=0.3)


@pytest.mark.parametrize("kmh", [5, 30, 80, 120])
def test_velocidad_conocida(calibrador, kmh):
    lecturas = recorrer(EstimadorVelocidad(calibrador, FPS), kmh, range(26))
    assert lecturas[-1] == pytest.approx(kmh, rel=1e-3)


def test_vale_en_cualquier_direccion(calibrador):
    diagonal = (math.sin(0.2), -math.cos(0.2))
    lecturas = recorrer(EstimadorVelocidad(calibrador, FPS), 60, range(26), (2, 35), diagonal)
    assert lecturas[-1] == pytest.approx(60, rel=1e-3)


def test_espera_medio_segundo(calibrador):
    lecturas = recorrer(EstimadorVelocidad(calibrador, 20), 40, range(12))
    assert lecturas[:10] == [None] * 10
    assert None not in lecturas[10:]


def test_los_fotogramas_perdidos_no_disparan_la_velocidad(calibrador):
    vistos = [n for n in range(26) if n % 3 and not 10 <= n <= 16]
    lecturas = recorrer(EstimadorVelocidad(calibrador, FPS), 90, vistos)
    assert lecturas[-1] == pytest.approx(90, rel=1e-3)


def test_el_temblor_de_la_caja_apenas_influye(calibrador):
    estimador = EstimadorVelocidad(calibrador, FPS)
    recorrer(estimador, 80, range(40), ruido=1.0)
    assert estimador.medianas()[1] == pytest.approx(80, rel=0.03)


def test_no_mide_fuera_del_tramo(calibrador):
    estimador = EstimadorVelocidad(calibrador, FPS)
    assert recorrer(estimador, 80, range(26), inicio=(-3, 1)) == [None] * 26
    assert estimador.medianas() == {}


def test_un_salto_de_la_caja_no_da_velocidad(calibrador):
    estimador = EstimadorVelocidad(calibrador, FPS)
    recorrer(estimador, 60, range(13))
    assert estimador.actualizar(1, a_pixeles((5, 24)), 13) is None


def test_cada_vehiculo_lleva_su_cuenta(calibrador):
    estimador = EstimadorVelocidad(calibrador, FPS)
    recorrer(estimador, 50, range(26), id_=1)
    recorrer(estimador, 100, range(26), inicio=(8, 1), id_=2)
    assert estimador.medianas() == {
        1: pytest.approx(50, rel=1e-3),
        2: pytest.approx(100, rel=1e-3),
    }

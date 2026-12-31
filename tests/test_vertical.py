import numpy as np
import pytest
import supervision as sv

from radar.config import Escena, Linea
from radar.vertical import RESOLUCION_VERTICAL, Encuadre, elegir_encuadre


def escena(inicio, fin, resolucion=(800, 600)):
    ancho, alto = resolucion
    zona = ((0, 0), (ancho, 0), (ancho, alto), (0, alto))
    return Escena("calle", resolucion, zona, (Linea("a", inicio, fin, ("x", "y")),))


@pytest.mark.parametrize(
    ("resolucion", "linea", "esperado"),
    [
        ((800, 600), None, Encuadre(231, 0, 338, 600)),
        ((800, 600), ((300, 268), (500, 365)), Encuadre(231, 0, 338, 600)),
        ((800, 600), ((0, 300), (100, 300)), Encuadre(0, 0, 338, 600)),
        ((800, 600), ((700, 300), (800, 300)), Encuadre(462, 0, 338, 600)),
        ((1080, 1920), None, Encuadre(0, 0, 1080, 1920)),
        ((600, 1600), None, Encuadre(0, 266, 600, 1067)),
    ],
)
def test_encuadre_dentro_de_la_imagen(resolucion, linea, esperado):
    encuadre = elegir_encuadre(resolucion, escena(*linea, resolucion) if linea else None)
    assert (encuadre.ancho, encuadre.alto) == (esperado.ancho, esperado.alto)
    assert encuadre.x == pytest.approx(esperado.x, abs=1)
    assert encuadre.y == pytest.approx(esperado.y, abs=1)
    assert encuadre.x + encuadre.ancho <= resolucion[0]
    assert encuadre.y + encuadre.alto <= resolucion[1]


def test_imagen_mascara_y_caja_coinciden():
    fotograma = np.zeros((600, 800, 3), np.uint8)
    fotograma[300:340, 380:420] = 255
    mascaras = np.zeros((2, 600, 800), bool)
    mascaras[0, 300:340, 380:420] = True
    vehiculos = sv.Detections(
        xyxy=np.array([[380, 300, 420, 340], [10, 10, 50, 50]], float),
        mask=mascaras,
        class_id=np.array([3, 3]),
        tracker_id=np.array([7, 8]),
    )
    encuadre = elegir_encuadre((800, 600))
    movidos = encuadre.detecciones(vehiculos)
    # El segundo queda fuera del recorte.
    assert movidos.tracker_id.tolist() == [7]
    imagen = encuadre.fotograma(fotograma)
    assert imagen.shape == (*RESOLUCION_VERTICAL[::-1], 3)
    x1, y1, x2, y2 = movidos.xyxy[0].round().astype(int)
    assert imagen[y1 + 8 : y2 - 8, x1 + 8 : x2 - 8].min() > 240
    assert movidos.mask[0].sum() == pytest.approx((x2 - x1) * (y2 - y1), rel=0.03)


def test_sin_vehiculos():
    vacias = sv.Detections.empty()
    vacias.tracker_id = np.array([], int)
    assert len(elegir_encuadre((800, 600)).detecciones(vacias)) == 0


def test_la_linea_se_mueve_con_la_imagen():
    original = escena((300, 268), (500, 365))
    encuadre = elegir_encuadre((800, 600), original)
    linea = encuadre.escena(original).lineas[0]
    assert (linea.inicio[0] + linea.fin[0]) / 2 == pytest.approx(540, abs=5)
    assert linea.inicio[1] == round(268 * 3.2)

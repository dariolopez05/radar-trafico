import pytest

from radar.config import cargar_escena, guardar_escena
from radar.conteo import Contador
from radar.editor import Trazado
from tests.test_conteo import recorrer, sentidos


def trazar(linea):
    trazado = Trazado((400, 300))
    for punto in [(3, 100), (395, 100), (398, 297), (2, 299)]:
        trazado.anadir(*punto, iman=5)
    trazado.confirmar()
    for punto in linea:
        trazado.anadir(*punto)
    return trazado


def test_crea_una_escena_valida_y_pega_los_puntos_al_borde(tmp_path):
    trazado = trazar([(20, 150), (200, 150)])
    assert trazado.confirmar()
    escena = trazado.crear_escena("prueba")
    assert escena.zona == ((0, 100), (400, 100), (400, 300), (0, 300))
    guardar_escena(escena, tmp_path / "a.toml")
    assert cargar_escena(tmp_path / "a.toml") == escena


def test_no_cierra_una_zona_sin_forma():
    trazado = Trazado((400, 300))
    trazado.anadir(10, 10)
    trazado.anadir(10, 10)
    trazado.anadir(50, 10)
    assert not trazado.confirmar()
    assert not trazado.zona_cerrada


def test_deshacer_retrocede_paso_a_paso():
    trazado = trazar([(20, 150), (200, 150)])
    for _ in range(3):
        trazado.deshacer()
    assert (trazado.linea, trazado.zona_cerrada, len(trazado.zona)) == ([], False, 4)
    for _ in range(10):
        trazado.deshacer()
    assert trazado.zona == []


@pytest.mark.parametrize("extremos", [[(20, 150), (200, 150)], [(200, 150), (20, 150)]])
def test_el_sentido_no_depende_de_por_donde_se_empieza(extremos):
    contador = Contador(trazar(extremos).crear_escena("p").lineas, fps=25)
    assert sentidos(recorrer(range(100, 200, 5), contador=contador)) == ["se acerca"]


@pytest.mark.parametrize("extremos", [[(100, 110), (100, 200)], [(100, 200), (100, 110)]])
def test_sentidos_de_una_linea_vertical(extremos):
    contador = Contador(trazar(extremos).crear_escena("p").lineas, fps=25)
    for x in range(50, 150, 5):
        recorrer([150], x=x, contador=contador)
    assert sentidos(contador) == ["hacia la derecha"]


def test_avisa_y_deja_corregir():
    trazado = Trazado((400, 300))
    for punto in [(10, 10), (300, 200), (300, 10), (10, 200)]:
        trazado.anadir(*punto)
    assert not trazado.confirmar()
    assert "se cruza" in trazado.ayuda
    trazado.deshacer()
    trazado.confirmar()
    assert trazado.zona_cerrada
    trazado.anadir(10, 280)
    trazado.anadir(300, 280)
    assert not trazado.confirmar()
    assert "no pasa por la zona" in trazado.ayuda

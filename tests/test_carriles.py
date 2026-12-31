import numpy as np
import pytest

from radar.carriles import carril_de, separar_carriles


def asignar_carriles(posiciones):
    limites = separar_carriles(posiciones.values())
    return {} if limites is None else {i: carril_de(x, limites) for i, x in posiciones.items()}


def trafico(*carriles, semilla=0):
    """Cada carril es (centro en metros, cuántos vehículos)."""
    azar = np.random.default_rng(semilla)
    x = [v for centro, n in carriles for v in azar.normal(centro, 0.3, n)]
    return dict(enumerate(x))


@pytest.mark.parametrize("semilla", range(5))
def test_separa_carriles_y_los_numera_de_izquierda_a_derecha(semilla):
    asignados = asignar_carriles(
        trafico((8, 60), (11.4, 30), (16.7, 50), (20, 90), semilla=semilla)
    )
    assert [asignados[i] for i in (0, 59, 60, 89, 90, 139, 140, 229)] == [1, 1, 2, 2, 3, 3, 4, 4]


def test_quien_cambia_de_carril_no_crea_uno_nuevo():
    posiciones = trafico((8, 60), (11.4, 60)) | {500: 9.5, 501: 9.9}
    asignados = asignar_carriles(posiciones)
    assert set(asignados.values()) == {1, 2}
    assert len(asignados) == 122


def test_un_solo_carril():
    assert set(asignar_carriles(trafico((5, 40))).values()) == {1}
    assert set(asignar_carriles(dict.fromkeys(range(20), 3.0)).values()) == {1}


def test_con_pocos_vehiculos_no_se_inventa_carriles():
    assert asignar_carriles(trafico((8, 4), (12, 4))) == {}
    assert asignar_carriles({}) == {}


def test_con_poco_trafico_uno_suelto_no_es_un_carril():
    posiciones = dict(enumerate([5.0] * 6 + [9.0] * 6)) | {50: 7.0}
    assert set(asignar_carriles(posiciones).values()) == {1, 2}
    assert asignar_carriles({i: 5.0 * i for i in range(12)}) == {}

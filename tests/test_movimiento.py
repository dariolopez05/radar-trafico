import numpy as np
import supervision as sv

from radar.movimiento import FiltroInmoviles


def pasar(filtro, caja):
    detecciones = sv.Detections(
        xyxy=np.array([caja], dtype=float), tracker_id=np.array([7]), class_id=np.array([8])
    )
    return len(filtro.filtrar(detecciones)) == 1


def test_una_senal_que_tiembla_no_aparece():
    azar = np.random.default_rng(0)
    filtro = FiltroInmoviles()
    for _ in range(500):
        assert not pasar(filtro, np.array([600, 60, 660, 120]) + azar.normal(0, 1.5, 4))


def test_un_objeto_fijo_medio_tapado_no_aparece():
    filtro = FiltroInmoviles()
    for i in range(100):
        assert not pasar(filtro, [600, 60, 660 - min(i, 40), 120])


def test_un_objeto_fijo_detectado_a_medias_no_aparece():
    # Caso real: del panel de la autovía a veces solo se detecta la parte central.
    filtro = FiltroInmoviles()
    for i in range(100):
        caja = [604, 78, 651, 114] if 40 <= i < 60 else [588, 61, 656, 117]
        assert not pasar(filtro, caja)


def test_un_vehiculo_en_marcha_aparece():
    filtro = FiltroInmoviles()
    assert any(pasar(filtro, [i * 2, 100, 60 + i * 2, 150]) for i in range(20))


def test_un_vehiculo_no_desaparece_al_pararse():
    filtro = FiltroInmoviles()
    for i in range(20):
        pasar(filtro, [i * 4, 100, 60 + i * 4, 150])
    assert all(pasar(filtro, [76, 100, 136, 150]) for _ in range(200))


def test_un_vehiculo_que_viene_de_frente_aparece():
    filtro = FiltroInmoviles()
    assert any(pasar(filtro, [300 - i, 200 - i, 360 + i, 250 + i]) for i in range(40))


def test_fotograma_sin_vehiculos():
    vacio = sv.Detections.empty()
    vacio.tracker_id = np.array([], dtype=int)
    assert len(FiltroInmoviles().filtrar(vacio)) == 0

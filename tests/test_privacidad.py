import numpy as np
import supervision as sv

from radar.privacidad import Pixelador


def ruido():
    return np.random.default_rng(0).integers(0, 255, (200, 300, 3), dtype=np.uint8)


def una(caja, clase=3):
    return sv.Detections(
        xyxy=np.array([caja], dtype=float),
        class_id=np.array([clase]),
        confidence=np.array([0.9]),
    )


def test_vehiculo_lejano_pixela_solo_la_mitad_inferior():
    original = ruido()
    resultado = Pixelador().aplicar(original.copy(), una([50, 40, 110, 140]))
    assert np.array_equal(resultado[40:90, 50:110], original[40:90, 50:110])
    assert resultado[90:140, 50:110].std() < original[90:140, 50:110].std() / 2


def test_vehiculo_cercano_tambien_oculta_a_los_ocupantes():
    original = ruido()
    resultado = Pixelador().aplicar(original.copy(), una([50, 40, 150, 140]))
    assert resultado[40:90, 50:150].std() < original[40:90, 50:150].std() / 2


def test_persona_pixela_la_cabeza():
    original = ruido()
    resultado = Pixelador().aplicar(original.copy(), una([50, 0, 90, 100], clase=1))
    assert not np.array_equal(resultado[0:35, 50:90], original[0:35, 50:90])
    assert np.array_equal(resultado[40:100, 50:90], original[40:100, 50:90])


def test_mantiene_la_zona_si_falla_la_deteccion_y_luego_la_suelta():
    pixelador = Pixelador(fotogramas_extra=2)
    original = ruido()
    pixelador.aplicar(original.copy(), una([50, 40, 150, 140]))
    for _ in range(2):
        resultado = pixelador.aplicar(original.copy(), sv.Detections.empty())
        assert not np.array_equal(resultado, original)
    assert np.array_equal(pixelador.aplicar(original.copy(), sv.Detections.empty()), original)


def test_cajas_fuera_de_la_imagen():
    Pixelador().aplicar(ruido(), una([-20, 150, 400, 260]))
    Pixelador().aplicar(ruido(), una([400, 300, 500, 400]))


def test_protege_al_perdido_aunque_otro_vehiculo_lo_roce():
    pixelador = Pixelador()
    original = ruido()
    pixelador.aplicar(original.copy(), una([50, 40, 150, 140]))
    resultado = pixelador.aplicar(original.copy(), una([140, 40, 240, 140]))
    assert not np.array_equal(resultado[90:140, 50:140], original[90:140, 50:140])

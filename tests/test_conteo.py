import numpy as np
import supervision as sv

from radar.config import Linea
from radar.conteo import Contador, ZonaCalzada

COCHE, CAMION = 3, 8
LINEA = Linea("principal", (0, 100), (200, 100), ("sube", "baja"))


def en(*vehiculos):
    """Cada vehículo es (id, x, y, clase), con (x, y) en el punto de apoyo."""
    if not vehiculos:
        vacio = sv.Detections.empty()
        vacio.tracker_id = np.array([], dtype=int)
        vacio.class_id = np.array([], dtype=int)
        return vacio
    return sv.Detections(
        xyxy=np.array([[x - 10, y - 20, x + 10, y] for _, x, y, _ in vehiculos], dtype=float),
        tracker_id=np.array([v[0] for v in vehiculos]),
        class_id=np.array([v[3] for v in vehiculos]),
    )


def recorrer(alturas, x=100, contador=None):
    contador = contador or Contador([LINEA], fps=25)
    for i, y in enumerate(alturas):
        contador.actualizar(en() if y is None else en((1, x, y, COCHE)), i)
    return contador


def sentidos(contador):
    return [c.sentido for c in contador.cruces]


def test_cuenta_una_vez_y_en_el_sentido_correcto():
    assert sentidos(recorrer(range(50, 150, 5))) == ["baja"]
    assert sentidos(recorrer(range(150, 50, -5))) == ["sube"]


def test_una_caja_que_tiembla_sobre_la_linea_no_cuenta():
    assert sentidos(recorrer([90] * 5 + [105, 95] * 30)) == []


def test_no_cuenta_al_que_se_para_antes():
    assert sentidos(recorrer([50, 60, 70, 80] + [90] * 50)) == []


def test_cuenta_aunque_el_modelo_lo_pierda_al_cruzar():
    assert sentidos(recorrer([80, 85, 90] + [None] * 20 + [120, 125, 130, 135])) == ["baja"]


def test_a_60_fps_tambien_recuerda_un_segundo():
    contador = Contador([LINEA], fps=60)
    recorrer([80, 85, 90] + [None] * 55 + [120, 125, 130, 135], contador=contador)
    assert sentidos(contador) == ["baja"]


def test_no_cuenta_al_que_pasa_por_fuera_de_la_linea():
    assert sentidos(recorrer(range(50, 150, 5), x=300)) == []


def test_ida_y_vuelta_son_dos_cruces():
    assert sentidos(recorrer([*range(50, 150, 5), *range(150, 50, -5)])) == ["baja", "sube"]


def test_separa_por_tipo_y_usa_el_tipo_mas_reciente():
    contador = Contador([LINEA], fps=25)
    for i, y in enumerate(range(50, 200, 5)):
        # El vehículo 2 se toma por un coche hasta después de cruzar.
        clase = COCHE if y < 150 else CAMION
        contador.actualizar(en((1, 50, y, COCHE), (2, 150, y, clase)), i)
    assert contador.totales() == {
        ("principal", "sube"): {},
        ("principal", "baja"): {COCHE: 1, CAMION: 1},
    }


def test_cada_linea_cuenta_por_separado():
    otra = Linea("segunda", (0, 130), (200, 130), ("sube", "baja"))
    contador = Contador([LINEA, otra], fps=25)
    recorrer(range(50, 120, 5), contador=contador)
    assert [c.linea for c in contador.cruces] == ["principal"]


def test_la_zona_usa_el_punto_de_apoyo_e_incluye_el_borde():
    zona = ZonaCalzada([(0, 100), (200, 100), (200, 300), (0, 300)])
    vehiculos = en((1, 100, 90, COCHE), (2, 100, 110, COCHE), (3, 100, 300, COCHE))
    assert zona.filtrar(vehiculos).tracker_id.tolist() == [2, 3]
    assert len(zona.filtrar(en())) == 0


def test_el_cruce_espera_a_que_se_confirme_el_movimiento():
    contador = Contador([LINEA], fps=25)
    for i, y in enumerate([90, 95, 105, 110, 115, 120]):
        assert contador.actualizar(en((1, 100, y, COCHE)), i, en_marcha=set()) == []
    assert len(contador.actualizar(en((1, 100, 125, COCHE)), 6, en_marcha={1})) == 1
    assert contador.actualizar(en((1, 100, 130, COCHE)), 7, en_marcha={1}) == []
    assert [c.fotograma for c in contador.cruces] == [4]


def test_un_objeto_fijo_que_salta_la_linea_nunca_cuenta():
    contador = Contador([LINEA], fps=25)
    for i, y in enumerate([90] * 10 + [110] * 10):
        contador.actualizar(en((1, 100, y, COCHE)), i, en_marcha=set())
    assert contador.cruces == []

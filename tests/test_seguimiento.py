import numpy as np
import supervision as sv

from radar.seguimiento import Seguidor

COCHE, CAMION = 3, 8


def detecciones(*filas):
    """Cada fila es (x, clase, confianza): un vehículo de 100x80 píxeles."""
    return sv.Detections(
        xyxy=np.array([[x, 100, x + 100, 180] for x, _, _ in filas], dtype=float).reshape(-1, 4),
        class_id=np.array([clase for _, clase, _ in filas], dtype=int),
        confidence=np.array([confianza for _, _, confianza in filas], dtype=float),
    )


def test_mantiene_el_id_aunque_falten_detecciones():
    seguidor = Seguidor(fps=25)
    vistos = set()
    for i in range(40):
        oculto = 15 <= i < 20
        fila = [] if oculto else [(i * 5, COCHE, 0.8)]
        vistos.update(seguidor.actualizar(detecciones(*fila)).tracker_id.tolist())
    assert len(vistos) == 1


def test_dos_vehiculos_tienen_id_distinto():
    seguidor = Seguidor(fps=25)
    for i in range(10):
        resultado = seguidor.actualizar(detecciones((i * 5, COCHE, 0.8), (600 + i * 5, COCHE, 0.8)))
    assert len(set(resultado.tracker_id.tolist())) == 2


def test_una_deteccion_dudosa_no_crea_vehiculo_pero_lo_prolonga():
    seguidor = Seguidor(fps=25)
    for i in range(10):
        assert len(seguidor.actualizar(detecciones((i * 5, COCHE, 0.3)))) == 0

    seguidor = Seguidor(fps=25)
    for i in range(20):
        resultado = seguidor.actualizar(detecciones((i * 5, COCHE, 0.8 if i < 10 else 0.3)))
    assert len(resultado) == 1


def test_el_tipo_no_parpadea():
    seguidor = Seguidor(fps=25)
    for i in range(20):
        clase = CAMION if i == 19 else COCHE
        resultado = seguidor.actualizar(detecciones((i * 5, clase, 0.8)))
    assert resultado.class_id.tolist() == [COCHE]


def test_doble_deteccion_cuenta_como_un_vehiculo():
    seguidor = Seguidor(fps=25)
    for i in range(10):
        resultado = seguidor.actualizar(detecciones((i * 5, COCHE, 0.8), (i * 5 + 2, CAMION, 0.6)))
    assert len(resultado) == 1


def test_con_el_tiempo_real_aguanta_los_saltos_de_imagenes():
    def ids_al_final(con_tiempo):
        seguidor = Seguidor(fps=12.5)
        for i in [0, 1, 2, 3, 4, 5, 8, 11, 14, 17, 20]:
            segundo = i / 12.5 if con_tiempo else None
            seguidos = seguidor.actualizar(detecciones((i * 60, COCHE, 0.8)), segundo)
        return seguidos.tracker_id.tolist()

    assert ids_al_final(con_tiempo=True) == [0]
    assert ids_al_final(con_tiempo=False) == []

import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest

from radar.almacen import Almacen, _resumir
from radar.conteo import Cruce
from radar.pipeline import Posicion, Resumen


def resumen():
    posiciones = [
        Posicion(n, id_, (10.5 * id_, float(n)), (1.25, n / 3) if n > 2 else None)
        for n in range(5)
        for id_ in (1, 2, 3)
    ]
    return Resumen(
        fotogramas=4000,
        esperados=4000,
        fps=25,
        tipo_por_id={1: "coche", 2: "camión", 3: "coche"},
        velocidad_por_id={1: 60.0, 3: 80.0},
        cruces=[
            Cruce(100, 1, "a", "sube"),
            Cruce(1600, 2, "a", "baja"),
            Cruce(1700, 3, "a", "sube"),
        ],
        posiciones=posiciones,
    )


@pytest.fixture
def almacen(tmp_path):
    return Almacen(tmp_path / "nueva" / "radar.db")


def test_lo_guardado_coincide_con_el_analisis(almacen):
    numero = almacen.guardar(resumen(), Path("a/v.mp4"), Path("e.toml"), "medium")
    (guardado,) = almacen.listar()
    assert (guardado.id, guardado.video, guardado.escena) == (numero, "a/v.mp4", "e.toml")
    assert (guardado.vehiculos, guardado.cruces, guardado.incompleto) == (3, 3, False)
    baja, sube = almacen.por_sentido(numero)
    assert (sube.sentido, sube.tipos, sube.velocidad_mediana) == ("sube", Counter(coche=2), 70)
    assert (baja.tipos, baja.velocidad_mediana) == (Counter({"camión": 1}), None)
    assert almacen.por_minuto(numero) == {0: 1, 1: 2}


def test_conserva_las_posiciones_exactas(almacen, tmp_path):
    almacen.guardar(resumen(), Path("v.mp4"), None, "medium")
    with closing(sqlite3.connect(tmp_path / "nueva" / "radar.db")) as conexion:
        filas = conexion.execute(
            "SELECT fotograma, x, y, x_m, y_m FROM posiciones WHERE vehiculo_id = 2"
        ).fetchall()
        rango = conexion.execute(
            "SELECT primer_fotograma, ultimo_fotograma FROM vehiculos WHERE id = 2"
        ).fetchone()
    assert filas[0] == (0, 21, 0, None, None)
    assert filas[4] == (4, 21, 4, 1.25, 4 / 3)
    assert rango == (0, 4)


def test_repetir_un_analisis_no_borra_el_anterior(almacen, tmp_path):
    primero = almacen.guardar(resumen(), Path("v.mp4"), None, "medium")
    almacen = Almacen(tmp_path / "nueva" / "radar.db")
    segundo = almacen.guardar(resumen(), Path("v.mp4"), None, "nano")
    assert [a.id for a in almacen.listar()] == [primero, segundo]
    assert sum(s.tipos.total() for s in almacen.por_sentido(primero)) == 3


def test_si_falla_no_queda_nada_a_medias(almacen):
    roto = resumen()
    roto.cruces.append(Cruce(5, 99, "a", "sube"))
    with pytest.raises(sqlite3.IntegrityError):
        almacen.guardar(roto, Path("v.mp4"), None, "medium")
    assert almacen.listar() == []


def test_un_analisis_vacio_se_puede_guardar(almacen):
    numero = almacen.guardar(Resumen(fotogramas=10, fps=25), Path("v.mp4"), None, "medium")
    assert almacen.por_sentido(numero) == []
    assert almacen.por_minuto(numero) == {}


def test_actualiza_las_bases_de_datos_antiguas(almacen, tmp_path):
    ruta = tmp_path / "nueva" / "radar.db"
    almacen.guardar(resumen(), Path("v.mp4"), None, "medium")
    with closing(sqlite3.connect(ruta)) as conexion:
        conexion.execute("ALTER TABLE analisis DROP COLUMN salida")
        conexion.commit()
    (antiguo,) = Almacen(ruta).listar()
    assert (antiguo.cruces, antiguo.salida) == (3, None)


def test_un_video_sobrescrito_deja_de_ser_del_analisis_anterior(almacen):
    for _ in range(2):
        almacen.guardar(resumen(), Path("v.mp4"), None, "medium", Path("s.mp4"))
    almacen.guardar(resumen(), Path("v.mp4"), None, "medium")
    assert [a.salida for a in almacen.listar()] == [None, "s.mp4", None]
    almacen.olvidar_video(Path("s.mp4"))
    assert [a.salida for a in almacen.listar()] == [None] * 3


def test_ficha_de_cada_vehiculo(almacen):
    fps, ids = 25, range(12)
    posiciones, cruces = [], []
    for i in ids:
        for n in range(50):
            x = 5.0 if i % 2 else 9.0
            if i == 3:
                x += 4 * n / 49  # Cambia de carril a mitad del tramo.
            # 20 m/s son 72 km/h.
            metros = (x, 20 * n / fps)
            posiciones.append(Posicion(i * 50 + n, i, (float(n), 1.0), metros))
        cruces.append(Cruce(i * 50 + 25, i, "principal", "sube"))
    numero = almacen.guardar(
        Resumen(
            fotogramas=600,
            fps=fps,
            tipo_por_id=dict.fromkeys(ids, "coche"),
            velocidad_por_id=dict.fromkeys(ids, 72.0),
            cruces=cruces,
            posiciones=posiciones,
        ),
        Path("v.mp4"),
        None,
        "medium",
    )
    fichas = almacen.cruces(numero)
    assert (fichas[0].carril_inicial, fichas[0].carril) == (2, 2)
    assert (fichas[3].carril_inicial, fichas[3].carril) == (1, 2)
    normal = fichas[5]
    assert normal.velocidad_minima == pytest.approx(72, abs=0.1)
    assert normal.velocidad_maxima == pytest.approx(72, abs=0.1)
    assert normal.recorrido_m == pytest.approx(20 * 49 / fps)
    assert (normal.aparece, normal.desaparece) == (10, 11.96)
    # Por el carril 1 pasó antes el 1; el 3 ya había cambiado al 2.
    assert normal.separacion_s == pytest.approx(8)
    assert fichas[0].separacion_s is None

    puntos = almacen.recorrido(numero, 5)
    assert len(puntos) == 50
    assert puntos[3].velocidad_kmh is None
    assert puntos[-1].velocidad_kmh == pytest.approx(72, abs=0.1)
    assert [s.vehiculo for s in almacen.situacion(numero, 10.0)] == [5]


def test_un_salto_del_seguimiento_no_es_un_cambio_de_carril():
    limites = [7.0]
    tiempo = np.arange(50) / 25
    x = np.linspace(5, 9, 50)
    normal = _resumir(np.column_stack([tiempo, x, tiempo * 20]), limites)
    assert (normal.carril_inicial, normal.carril, normal.dudoso) == (1, 2, False)
    x = np.where(tiempo < 1, 5.0, 9.0)
    saltado = _resumir(np.column_stack([tiempo, x, tiempo * 20]), limites)
    assert saltado.dudoso
    assert saltado.carril_inicial == saltado.carril

import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest

from radar.almacen import Almacen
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

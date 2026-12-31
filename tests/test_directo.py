import time
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from radar import directo, pipeline
from radar.config import Calibracion, Escena, Linea
from radar.conteo import Cruce
from radar.directo import Camara, Directo, cargar_camaras
from radar.video import ErrorVideo

CAMARA = Camara("e6", "E6", "http://prueba", "e6", "autor", "licencia", "enlace")
ESCENA = Escena(
    "e6",
    (64, 48),
    ((0, 0), (64, 0), (64, 48), (0, 48)),
    (Linea("principal", (0, 20), (64, 20), ("sube", "baja")),),
)


class AnalizadorFalso:
    """Un vehículo nuevo cruza en cada fotograma, alternando dos carriles."""

    def __init__(self, *_, pixelar, con_saltos):
        assert con_saltos and not pixelar
        self.indices = []

    def procesar(self, fotograma, indice):
        self.indices.append(indice)
        i = len(self.indices)
        return SimpleNamespace(
            fotograma=fotograma,
            vehiculos=SimpleNamespace(tracker_id=np.array([i]), class_id=np.array([3])),
            nuevos=[Cruce(indice, i, "principal", "sube")],
            velocidades={i: 60.0 + i},
            posiciones=[pipeline.Posicion(indice, i, (1.0, 1.0), (4.0 if i % 2 else 8.0, 1.0))],
            ocultos=[],
        )

    def totales(self):
        return {}


@pytest.fixture
def montaje(monkeypatch):
    dibujo = SimpleNamespace(dibujar=lambda imagen, *_: imagen)
    monkeypatch.setattr(pipeline, "Analizador", AnalizadorFalso)
    monkeypatch.setattr("radar.dibujo.Dibujante", lambda *_: dibujo)
    monkeypatch.setattr("radar.dibujo.DibujanteConteo", lambda *_: dibujo)
    monkeypatch.setattr(directo, "PAUSA_INTENTO_S", 0.01)
    monkeypatch.setattr(directo, "medir_emision", lambda _: (64, 48))
    return monkeypatch


def emision(cortes):
    """Cada elemento es cuántos fotogramas llegan antes de cortarse."""
    pendientes = iter(cortes)

    class EmisionFalsa:
        def __init__(self, *_):
            self.cuantos = next(pendientes, 0)

        def __iter__(self):
            for _ in range(self.cuantos):
                time.sleep(0.01)
                yield np.zeros((48, 64, 3), np.uint8)

        def cerrar(self):
            pass

    return EmisionFalsa


def esperar(condicion):
    limite = time.monotonic() + 5
    while not condicion():
        assert time.monotonic() < limite
        time.sleep(0.01)


def test_cuenta_mide_y_se_para(montaje):
    montaje.setattr(directo, "Emision", emision([100_000]))
    sesion = Directo(CAMARA, ESCENA)
    esperar(lambda: sesion.situacion().totales["sube"] >= 30)
    s = sesion.situacion()
    assert (s.estado, s.totales["baja"]) == ("en_directo", 0)
    assert s.vehiculos[0].vehiculo > s.vehiculos[-1].vehiculo
    assert {v.vehiculo % 2: v.carril for v in s.vehiculos} == {1: 1, 0: 2}
    assert s.vehiculos[0].separacion_s == pytest.approx(2 / directo.FPS)
    assert s.vehiculos[0].velocidad_kmh == 60 + s.vehiculos[0].vehiculo
    assert sesion.imagen()[1].startswith(b"\xff\xd8")
    sesion.parar(espera=5)
    assert not sesion.activo
    assert sesion.situacion().estado == "parado"


def test_se_recupera_de_un_corte(montaje):
    montaje.setattr(directo, "Emision", emision([3, 100_000]))
    sesion = Directo(CAMARA, ESCENA)
    esperar(lambda: sesion.situacion().totales["sube"] >= 60)
    assert sesion.situacion().estado == "en_directo"
    sesion.parar(espera=5)


def test_avisa_si_la_camara_no_responde(montaje):
    montaje.setattr(directo, "Emision", emision([]))
    sesion = Directo(CAMARA, ESCENA)
    esperar(lambda: not sesion.activo)
    s = sesion.situacion()
    assert s.estado == "error"
    assert "no responde" in s.error


def test_avisa_si_la_camara_cambia_de_tamano(montaje):
    montaje.setattr(directo, "medir_emision", lambda _: (1920, 1080))
    sesion = Directo(CAMARA, ESCENA)
    esperar(lambda: not sesion.activo)
    assert "1920" in sesion.situacion().error


def test_se_para_sin_publico(montaje):
    montaje.setattr(directo, "ESPERA_SIN_PUBLICO_S", 0.1)
    montaje.setattr(directo, "Emision", emision([100_000]))
    sesion = Directo(CAMARA, ESCENA)
    esperar(lambda: not sesion.activo)
    assert sesion.situacion().estado == "parado"


def test_parar_mientras_conecta(montaje):
    def falla(_):
        raise ErrorVideo("nada")

    montaje.setattr(directo, "medir_emision", falla)
    montaje.setattr(directo, "PAUSA_INTENTO_S", 30)
    sesion = Directo(CAMARA, ESCENA)
    sesion.parar(espera=5)
    assert sesion.situacion().estado == "parado"


def test_si_va_lento_se_salta_fotogramas_sin_perder_el_tiempo_real():
    def camara():
        for i in range(60):
            time.sleep(0.002)
            yield i

    vistos = []
    for numero, fotograma in directo.recientes(camara()):
        assert numero == fotograma
        vistos.append(numero)
        time.sleep(0.01)
    assert vistos == sorted(vistos)
    assert len(vistos) < 50
    assert vistos[-1] == 59


def test_lee_las_camaras(tmp_path):
    assert cargar_camaras(tmp_path / "no.toml") == {}
    ruta = tmp_path / "c.toml"
    campos = ["id", "nombre", "url", "escena", "autor", "licencia", "enlace"]
    ruta.write_text("[[camaras]]\n" + "\n".join(f'{c} = "a"' for c in campos))
    assert cargar_camaras(ruta)["a"].autor == "a"


def test_usa_los_carriles_de_la_escena_desde_el_primero(montaje):
    esquinas = ((10, 5), (50, 5), (60, 40), (2, 40))
    escena = replace(ESCENA, calibracion=Calibracion(esquinas, 12, 30, (6.0,)))
    montaje.setattr(directo, "Emision", emision([2]))
    sesion = Directo(CAMARA, escena)
    esperar(lambda: sesion.situacion().totales["sube"] == 2)
    assert [v.carril for v in sesion.situacion().vehiculos] == [2, 1]
    sesion.parar(espera=5)


def test_avisa_de_un_vehiculo_parado(montaje):
    class ConAveria(AnalizadorFalso):
        def procesar(self, fotograma, indice):
            paso = super().procesar(fotograma, indice * 10)
            paso.vehiculos.tracker_id = np.array([7])
            paso.nuevos, paso.velocidades = [], {7: 0.5}
            paso.posiciones = [pipeline.Posicion(indice, 7, (1.0, 1.0), (4.0, 10.0))]
            return paso

    esquinas = ((10, 5), (50, 5), (60, 40), (2, 40))
    calibracion = Calibracion(esquinas, 12, 30, (6.0,), (True, False), (1.0, 11.0))
    montaje.setattr(pipeline, "Analizador", ConAveria)
    montaje.setattr(directo, "FPS", 5)
    montaje.setattr(directo, "Emision", emision([40, 100_000]))
    sesion = Directo(CAMARA, replace(ESCENA, calibracion=calibracion))
    esperar(lambda: sesion.situacion().avisos)
    aviso = sesion.situacion().avisos[0]
    assert (aviso.tipo, aviso.vehiculo, aviso.clase) == ("parado", 7, "coche")
    assert (aviso.carril, aviso.sentido, aviso.activo) == (1, "se acerca", True)
    assert aviso.segundos >= 5
    # Tras un corte no se sabe si sigue ahí: el primero termina y se vuelve a comprobar.
    esperar(lambda: len(sesion.situacion().avisos) == 2)
    assert [a.activo for a in sesion.situacion().avisos] == [True, False]
    sesion.parar(espera=5)
    assert not sesion.situacion().avisos[0].activo


def test_sin_calibrar_no_vigila_nada(montaje):
    montaje.setattr(directo, "Emision", emision([100_000]))
    sesion = Directo(CAMARA, ESCENA)
    esperar(lambda: sesion.situacion().totales["sube"] >= 5)
    assert (sesion.situacion().vigilados, sesion.situacion().avisos) == ((), [])
    sesion.parar(espera=5)


def test_consultar_sin_visita_no_impide_que_se_pare(montaje):
    montaje.setattr(directo, "ESPERA_SIN_PUBLICO_S", 0.3)
    montaje.setattr(directo, "Emision", emision([100_000]))
    sesion = Directo(CAMARA, ESCENA)
    esperar(lambda: sesion.situacion(visita=False).estado == "parado")


def test_quien_cruza_dos_lineas_cuenta_una_vez(montaje):
    class ConDosLineas(AnalizadorFalso):
        def procesar(self, fotograma, indice):
            paso = super().procesar(fotograma, indice)
            paso.nuevos.append(replace(paso.nuevos[0], linea="segunda"))
            return paso

    montaje.setattr(pipeline, "Analizador", ConDosLineas)
    montaje.setattr(directo, "Emision", emision([5]))
    sesion = Directo(CAMARA, ESCENA)
    esperar(lambda: len(sesion.situacion().vehiculos) == 10)
    assert sesion.situacion().totales["sube"] == 5
    sesion.parar(espera=5)

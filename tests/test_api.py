import dataclasses
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from radar import api, directo
from radar.almacen import Almacen
from radar.api import Carpetas, crear_app
from radar.conteo import Cruce
from radar.pipeline import Posicion, Resumen

ESCENA = """
nombre = "calle"
resolucion = [640, 480]
zona = [[0, 100], [640, 100], [640, 480], [0, 480]]
[[lineas]]
nombre = "principal"
inicio = [10, 300]
fin = [600, 300]
sentidos = ["sube", "baja"]
"""


def resumen():
    ids = range(1, 21)
    return Resumen(
        fotogramas=1000,
        esperados=1000,
        fps=25,
        tipo_por_id=dict.fromkeys(ids, "coche") | {3: "camión"},
        velocidad_por_id={i: 60.0 + i for i in ids if i != 5},
        cruces=[Cruce(i * 25, i, "principal", "sube" if i % 2 else "baja") for i in ids],
        # Los pares van por x = 9 m y los impares por x = 5 m.
        posiciones=[Posicion(i, i, (1.0, 2.0), (5.0 if i % 2 else 9.0, 1.0)) for i in ids],
    )


@pytest.fixture
def carpetas(tmp_path, monkeypatch):
    rutas = Carpetas(*(tmp_path / n for n in ("radar.db", "videos", "salidas", "escenas", "web")))
    for carpeta in (rutas.videos, rutas.salidas, rutas.escenas, rutas.web):
        carpeta.mkdir()
    (rutas.videos / "calle.mp4").write_bytes(b"x")
    (rutas.videos / "grande.MP4").write_bytes(b"x")
    (rutas.videos / "notas.txt").write_text("x")
    (rutas.escenas / "calle.toml").write_text(ESCENA)
    (rutas.escenas / "antes.toml").write_text(ESCENA)
    (rutas.escenas / "rota.toml").write_text("nombre =")
    (rutas.web / "index.html").write_text("<h1>panel</h1>")

    def medir(ruta):
        return (1920, 1080) if ruta.stem == "grande" else (640, 480)

    monkeypatch.setattr(api, "medir_resolucion", medir)
    return rutas


@pytest.fixture
def cliente(carpetas):
    salida = carpetas.salidas / "calle.mp4"
    salida.write_bytes(bytes(range(100)))
    Almacen(carpetas.base_datos).guardar(resumen(), Path("calle.mp4"), None, "medium", salida)
    with TestClient(crear_app(carpetas), base_url="http://127.0.0.1") as cliente:
        yield cliente


def esperar(cliente, estado):
    limite = time.monotonic() + 5
    while time.monotonic() < limite:
        if (trabajo := cliente.get("/api/trabajo").json()) and trabajo["estado"] == estado:
            return trabajo
        time.sleep(0.01)
    raise AssertionError(f"No llega a «{estado}»: {trabajo}")


def test_los_totales_coinciden_con_el_analisis(cliente):
    (analisis,) = cliente.get("/api/analisis").json()
    assert (analisis["id"], analisis["cruces"], analisis["fps"]) == (1, 20, 25)
    cruces = cliente.get("/api/analisis/1").json()["cruces"]
    assert [c["segundo"] for c in cruces] == list(range(1, 21))
    assert sum(c["sentido"] == "sube" for c in cruces) == 10
    assert {c["vehiculo"] % 2: c["carril"] for c in cruces} == {1: 1, 0: 2}
    assert cruces[4]["velocidad_kmh"] is None
    assert cruces[2]["tipo"] == "camión"


def test_csv_para_excel_en_espanol(cliente):
    respuesta = cliente.get("/api/analisis/1/cruces.csv")
    assert respuesta.content.startswith(b"\xef\xbb\xbf")
    filas = respuesta.content.decode("utf-8-sig").splitlines()
    assert len(filas) == 21
    assert filas[3] == "3,00;3;camión;principal;sube;1;63,0;;;2,00;0,0;0,12;0,12"
    assert filas[5].startswith("5,00;5;coche;principal;sube;1;;")


def test_el_video_se_puede_adelantar(cliente):
    parte = cliente.get("/api/analisis/1/video", headers={"Range": "bytes=10-19"})
    assert (parte.status_code, parte.content) == (206, bytes(range(10, 20)))


def test_video_borrado(cliente, carpetas):
    (carpetas.salidas / "calle.mp4").unlink()
    assert cliente.get("/api/analisis/1/video").status_code == 404


@pytest.mark.parametrize("ruta", ["", "/video", "/cruces.csv"])
def test_analisis_que_no_existe(cliente, ruta):
    assert cliente.get(f"/api/analisis/9{ruta}").status_code == 404


def test_solo_ofrece_escenas_de_la_misma_resolucion(cliente):
    assert cliente.get("/api/videos").json() == [
        {"nombre": "calle.mp4", "resolucion": [640, 480], "escenas": ["calle", "antes"]},
        {"nombre": "grande.MP4", "resolucion": [1920, 1080], "escenas": []},
    ]


def test_analiza_uno_a_la_vez_y_lo_guarda(carpetas):
    seguir = threading.Event()

    def procesar(video, escena, salida, _, avisar, almacen):
        avisar(5, 10)
        assert seguir.wait(5)
        return almacen.guardar(resumen(), video, escena, "medium", salida)

    peticion = {"video": "calle.mp4", "escena": "calle"}
    with TestClient(crear_app(carpetas, procesar), base_url="http://127.0.0.1") as cliente:
        assert cliente.get("/api/trabajo").json() is None
        assert cliente.post("/api/analisis", json=peticion).status_code == 202
        assert cliente.post("/api/analisis", json=peticion).status_code == 409
        seguir.set()
        trabajo = esperar(cliente, "terminado")
        assert (trabajo["analisis"], trabajo["fotogramas"], trabajo["total"]) == (1, 5, 10)
        assert cliente.get("/api/analisis/1").json()["analisis"]["video"].endswith("calle.mp4")


def test_se_puede_cancelar_y_volver_a_empezar(carpetas):
    def procesar(video, escena, salida, _, avisar, almacen):
        while True:
            avisar(1, None)
            time.sleep(0.005)

    peticion = {"video": "calle.mp4", "escena": "calle"}
    with TestClient(crear_app(carpetas, procesar), base_url="http://127.0.0.1") as cliente:
        for _ in range(2):
            assert cliente.post("/api/analisis", json=peticion).status_code == 202
            assert cliente.delete("/api/trabajo").status_code == 202
            esperar(cliente, "cancelado")
        assert cliente.get("/api/analisis").json() == []


def test_un_fallo_se_explica(carpetas):
    def procesar(*_):
        raise RuntimeError("sin memoria")

    with TestClient(crear_app(carpetas, procesar), base_url="http://127.0.0.1") as cliente:
        cliente.post("/api/analisis", json={"video": "calle.mp4", "escena": "calle"})
        assert esperar(cliente, "error")["error"] == "sin memoria"


@pytest.mark.parametrize(
    "peticion",
    [
        {"video": "../radar.db", "escena": "calle"},
        {"video": "notas.txt", "escena": "calle"},
        {"video": "calle.mp4", "escena": "../escenas/calle"},
        {"video": "calle.mp4", "escena": "rota"},
    ],
)
def test_no_acepta_archivos_de_fuera(cliente, peticion):
    assert cliente.post("/api/analisis", json=peticion).status_code == 404


def test_rechaza_peticiones_de_otras_webs(cliente):
    assert cliente.get("/api/analisis", headers={"Host": "malo.example"}).status_code == 400
    cuerpo = '{"video": "calle.mp4", "escena": "calle"}'
    respuesta = cliente.post(
        "/api/analisis", content=cuerpo, headers={"Content-Type": "text/plain"}
    )
    assert respuesta.status_code == 422


def test_sirve_el_panel(cliente):
    assert "panel" in cliente.get("/").text


def test_situacion_y_recorrido(cliente):
    assert cliente.get("/api/analisis/1/situacion?segundo=0.12").json() == [
        {"vehiculo": 3, "x": 1.0, "y": 2.0}
    ]
    (punto,) = cliente.get("/api/analisis/1/vehiculos/3").json()
    assert (punto["segundo"], punto["distancia_m"], punto["velocidad_kmh"]) == (0.12, 1.0, None)
    assert cliente.get("/api/analisis/1/vehiculos/99").status_code == 404


class DirectoFalso:
    def __init__(self, camara, escena):
        self.camara, self.activo = camara, True

    def situacion(self, visita=True):
        return directo.Situacion(
            self.camara.id, "en_directo", None, 1, 12.5, {"sube": 0}, [], [], ()
        )

    def imagen(self):
        self.activo = False
        return 1, b"jpeg"

    def parar(self, espera=None):
        self.activo = False


@pytest.fixture
def con_camara(carpetas, monkeypatch):
    rutas = dataclasses.replace(carpetas, camaras=carpetas.videos.parent / "camaras.toml")
    campos = ["nombre", "url", "escena", "autor", "licencia", "enlace"]
    lineas = ['id = "calle"', *(f'{c} = "calle"' for c in campos)]
    rutas.camaras.write_text("[[camaras]]\n" + "\n".join(lineas))
    monkeypatch.setattr(api, "Directo", DirectoFalso)
    return rutas


def test_directo_y_analisis_no_coinciden(con_camara):
    def procesar(video, escena, salida, _, avisar, almacen):
        while True:
            avisar(1, None)
            time.sleep(0.005)

    video = {"video": "calle.mp4", "escena": "calle"}
    with TestClient(crear_app(con_camara, procesar), base_url="http://127.0.0.1") as cliente:
        assert cliente.get("/api/directo").json() is None
        assert cliente.get("/api/directo/video").status_code == 404
        assert cliente.post("/api/directo", json={"camara": "http://malo"}).status_code == 404
        assert cliente.post("/api/directo", json={"camara": "calle"}).status_code == 202
        assert cliente.post("/api/directo", json={"camara": "calle"}).status_code == 409
        assert cliente.post("/api/analisis", json=video).status_code == 409
        assert cliente.delete("/api/directo").status_code == 202
        assert cliente.post("/api/analisis", json=video).status_code == 202
        assert cliente.post("/api/directo", json={"camara": "calle"}).status_code == 409
        cliente.delete("/api/trabajo")


def test_el_directo_llega_como_imagenes(con_camara):
    with TestClient(crear_app(con_camara), base_url="http://127.0.0.1") as cliente:
        cliente.post("/api/directo", json={"camara": "calle"})
        respuesta = cliente.get("/api/directo/video")
        assert b"Content-Type: image/jpeg\r\n\r\njpeg" in respuesta.content


def test_el_limite_sale_de_la_escena_del_analisis(cliente, carpetas):
    assert cliente.get("/api/analisis/1").json()["limite_kmh"] is None
    (carpetas.escenas / "via.toml").write_text(
        ESCENA.replace("[[lineas]]", "limite_kmh = 80\n[[lineas]]")
    )
    almacen = Almacen(carpetas.base_datos)
    for escena, limite in (("via", 80), ("calle", None), ("borrada", None)):
        numero = almacen.guardar(
            resumen(), Path("calle.mp4"), Path(f"escenas/{escena}.toml"), "medium", None
        )
        assert cliente.get(f"/api/analisis/{numero}").json()["limite_kmh"] == limite

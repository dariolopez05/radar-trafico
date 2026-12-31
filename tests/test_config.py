from pathlib import Path

import pytest

from radar.config import Calibracion, ErrorEscena, Escena, Linea, cargar_escena, guardar_escena

VALIDA = """
nombre = "calle"
resolucion = [640, 480]
zona = [[0, 100], [640, 100], [640, 480], [0, 480]]
[[lineas]]
nombre = "principal"
inicio = [10, 300]
fin = [600, 300]
sentidos = ["norte", "sur"]
"""


def cargar(carpeta, texto, codificacion="utf-8"):
    ruta = carpeta / "escena.toml"
    ruta.write_text(texto, encoding=codificacion)
    return cargar_escena(ruta)


def test_guardar_y_cargar_devuelve_lo_mismo(tmp_path):
    linea = Linea('acceso "norte" \\ año', (100, 10), (640, 400), ("sí", "no"))
    escena = Escena("mi cámara", (640, 480), ((0, 0), (640, 0), (640, 480)), (linea,))
    guardar_escena(escena, tmp_path / "nueva" / "a.toml")
    assert cargar_escena(tmp_path / "nueva" / "a.toml") == escena


def test_acepta_archivos_del_bloc_de_notas(tmp_path):
    assert cargar(tmp_path, VALIDA, "utf-8-sig").nombre == "calle"


@pytest.mark.parametrize(
    ("original", "cambio", "mensaje"),
    [
        ("[600, 300]", "[700, 300]", "fuera de la imagen"),
        ("[600, 300]", "[12, 300]", "demasiado corta"),
        ("[600, 300]", '["a", 300]', "enteros"),
        ("[600, 300]", "[true, 300]", "enteros"),
        ('["norte", "sur"]', '["norte"]', "dos «sentidos»"),
        ('["norte", "sur"]', '["sur", "sur"]', "se llaman igual"),
        ("zona = [[0, 100], [640, 100], [640, 480], [0, 480]]", "zona = [[0, 0]]", "3 puntos"),
        ("[640, 480], [0, 480]]", "[0, 480], [640, 480]]", "se cruza"),
        ("[640, 480], [0, 480]]", "[10, 100], [20, 100]]", "ninguna superficie"),
        ("300]\nfin = [600, 300]", "50]\nfin = [600, 50]", "no pasa por la zona"),
        ("[[lineas]]", "[[linea]]", "No se reconoce «linea»"),
        ("[[lineas]]", "[lineas]", "al menos una línea"),
        ('nombre = "calle"', "", "«nombre»"),
        ("[640, 480]\n", "[640, 480\n", "TOML"),
    ],
)
def test_explica_que_esta_mal(tmp_path, original, cambio, mensaje):
    assert original in VALIDA
    with pytest.raises(ErrorEscena, match=mensaje):
        cargar(tmp_path, VALIDA.replace(original, cambio, 1))


def test_archivo_inexistente(tmp_path):
    with pytest.raises(ErrorEscena, match="No se puede leer"):
        cargar_escena(tmp_path / "nada.toml")


def test_rechaza_un_video_de_otra_resolucion(tmp_path):
    escena = cargar(tmp_path, VALIDA)
    escena.comprobar_resolucion((640, 480))
    with pytest.raises(ErrorEscena, match="640x480"):
        escena.comprobar_resolucion((1920, 1080))


@pytest.mark.parametrize("ruta", sorted(Path("escenas").glob("*.toml")), ids=str)
def test_las_escenas_del_proyecto_son_validas(ruta):
    cargar_escena(ruta)


CALIBRADA = (
    VALIDA
    + """
[calibracion]
puntos_imagen = [[200, 120.5], [400, 120], [600, 460], [20, 460]]
ancho_m = 7
largo_m = 30.5
"""
)


def test_la_calibracion_se_conserva(tmp_path):
    escena = cargar(tmp_path, CALIBRADA)
    esquinas = ((200, 120.5), (400, 120), (600, 460), (20, 460))
    assert escena.calibracion == Calibracion(esquinas, 7, 30.5)
    guardar_escena(escena, tmp_path / "copia.toml")
    assert cargar_escena(tmp_path / "copia.toml") == escena


def test_la_calibracion_es_opcional(tmp_path):
    assert cargar(tmp_path, VALIDA).calibracion is None


@pytest.mark.parametrize(
    ("original", "cambio", "mensaje"),
    [
        (", [20, 460]]", "]", "exactamente 4"),
        ("[600, 460], [20, 460]", "[20, 460], [600, 460]", "en orden"),
        ("[400, 120], [600, 460]", "[300, 120], [400, 120]", "en orden"),
        (
            "[[200, 120.5], [400, 120], [600, 460], [20, 460]]",
            "[[400, 120], [600, 460], [20, 460], [200, 120.5]]",
            "en orden: lejos izquierda",
        ),
        ("[600, 460]", "[700, 460]", "fuera de la imagen"),
        ("[600, 460]", '["a", 460]', "dos números"),
        ("ancho_m = 7", "ancho_m = 0", "mayores que cero"),
        ("ancho_m = 7", "ancho_m = nan", "mayores que cero"),
        ("largo_m = 30.5", "", "mayores que cero"),
        ("largo_m", "largo", "No se reconoce «largo»"),
    ],
)
def test_explica_que_falla_en_la_calibracion(tmp_path, original, cambio, mensaje):
    assert original in CALIBRADA
    with pytest.raises(ErrorEscena, match=mensaje):
        cargar(tmp_path, CALIBRADA.replace(original, cambio, 1))


def test_los_limites_de_carril_se_conservan_y_se_comprueban(tmp_path):
    con = CALIBRADA + "limites_carriles_m = [3.5, 5]\n"
    escena = cargar(tmp_path, con)
    assert escena.calibracion.limites_carriles_m == (3.5, 5.0)
    guardar_escena(escena, tmp_path / "copia.toml")
    assert cargar_escena(tmp_path / "copia.toml") == escena
    for malo in ("[5, 3.5]", "[3, 3]", '["a"]', "3"):
        with pytest.raises(ErrorEscena, match="limites_carriles_m"):
            cargar(tmp_path, CALIBRADA + f"limites_carriles_m = {malo}\n")


def test_el_limite_de_velocidad_se_conserva_y_se_comprueba(tmp_path):
    escena = cargar(tmp_path, "limite_kmh = 80\n" + VALIDA)
    assert escena.limite_kmh == 80
    guardar_escena(escena, tmp_path / "copia.toml")
    assert cargar_escena(tmp_path / "copia.toml") == escena
    for malo in ("0", "-50", "true", "80.5", '"80"'):
        with pytest.raises(ErrorEscena, match="limite_kmh"):
            cargar(tmp_path, f"limite_kmh = {malo}\n" + VALIDA)


def test_el_sentido_de_los_carriles_y_los_arcenes_se_conservan_y_se_comprueban(tmp_path):
    oslo = Path("escenas/e6_oslo.toml").read_text(encoding="utf-8")
    escena = cargar(tmp_path, oslo)
    assert escena.calibracion.carriles_se_acercan == (True, True, False, False)
    assert escena.calibracion.arcenes_m == (6.0, 22.6)
    guardar_escena(escena, tmp_path / "copia.toml")
    assert cargar_escena(tmp_path / "copia.toml") == escena
    for original, cambio, mensaje in (
        ("[true, true, false, false]", "[true, false]", "necesita 4 valores"),
        ("[true, true, false, false]", "[1, 1, 0, 0]", "true o false"),
        ("limites_carriles_m = [9.8, 14.8, 18.4]", "", "necesita también"),
        ("[6.0, 22.6]", "[22.6, 6.0]", "menor a mayor"),
        ("[6.0, 22.6]", "[6.0]", "dos números"),
    ):
        assert original in oslo
        with pytest.raises(ErrorEscena, match=mensaje):
            cargar(tmp_path, oslo.replace(original, cambio))

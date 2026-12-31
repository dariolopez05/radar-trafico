from radar.entorno import comprobar_libreria


def test_libreria_presente():
    assert comprobar_libreria("json").correcto


def test_libreria_ausente_informa_sin_romper():
    resultado = comprobar_libreria("libreria_que_no_existe")
    assert not resultado.correcto
    assert "libreria_que_no_existe" in resultado.detalle

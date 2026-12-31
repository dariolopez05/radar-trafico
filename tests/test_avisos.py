import numpy as np
import pytest

from radar.avisos import Vigilante
from radar.config import Calibracion

ESQUINAS = ((0, 0), (10, 0), (10, 10), (0, 10))
# Como en Oslo: dos carriles vienen hacia la cámara y dos se alejan.
OSLO = Calibracion(ESQUINAS, 25.5, 36, (9.8, 14.8, 18.4), (True, True, False, False), (6.0, 22.6))
FPS = 12.5
LARGO = 36.0
CARRIL = {1: 8.2, 2: 11.2, 3: 16.9, 4: 20.0}


class Trafico:
    """Mueve vehículos inventados con el temblor de una detección real."""

    def __init__(self, calibracion=OSLO, ritmo=1.0):
        self.vigilante = Vigilante(calibracion)
        self._azar = np.random.default_rng(3)
        # Parte de las imágenes que se analizan.
        self._ritmo = ritmo

    def correr(self, segundos, trayectorias, desde=0.0, ocultos=()):
        """Cada trayectoria da (x, y, km/h) en un instante, o None si no está."""
        for i in range(round(segundos * FPS)):
            if self._azar.random() > self._ritmo:
                continue
            t = desde + i / FPS
            posiciones, velocidades = {}, {}
            for identificador, donde in trayectorias.items():
                lugar = donde(t)
                if lugar and 0 <= lugar[1] <= LARGO:
                    x, y = np.array(lugar[:2]) + self._azar.normal(0, 0.15, 2)
                    posiciones[identificador] = (x, y)
                    velocidades[identificador] = lugar[2]
            self.vigilante.actualizar(posiciones, velocidades, t, ocultos)
        return [(a.tipo, a.vehiculo, a.fin is None) for a in self.vigilante.avisos]


def marcha(x, kmh, sale=0.0, desde=0.0):
    """Hacia la cámara con velocidad positiva y alejándose con negativa."""
    return lambda t: (x, desde + (t - sale) * kmh / 3.6, abs(kmh)) if t >= sale else None


def normal(cuantos=40, cada=2.0, kmh=70):
    coches = {}
    for i in range(cuantos):
        carril = 1 + i % 4
        se_acerca = carril < 3
        coches[1000 + i] = marcha(
            CARRIL[carril], kmh if se_acerca else -kmh, i * cada, 0 if se_acerca else LARGO
        )
    return coches


@pytest.mark.parametrize("ritmo", [1.0, 0.56])
def test_el_trafico_normal_no_da_avisos(ritmo):
    # También despacio, a 45 km/h, y con uno que pisa la línea del arcén.
    trayectorias = normal() | {i + 5000: c for i, c in normal(kmh=45).items()}
    trayectorias[1] = marcha(6.7, 70, 3)
    assert Trafico(ritmo=ritmo).correr(90, trayectorias) == []


@pytest.mark.parametrize("ritmo", [1.0, 0.56])
def test_vehiculo_parado_entre_trafico_que_pasa(ritmo):
    def averiado(t):
        frenado = min(t, 4)
        return (CARRIL[1], 5 + 5 * frenado, 18 if t < 4 else 0.5) if t < 30 else None

    trafico = Trafico(ritmo=ritmo)
    pasan = normal()
    assert trafico.correr(8, {7: averiado} | pasan) == []
    assert trafico.correr(12, {7: averiado} | pasan, 8) == [("parado", 7, True)]
    aviso = trafico.vigilante.avisos[0]
    assert (aviso.carril, aviso.se_acerca, aviso.en_arcen) == (1, True, False)
    assert aviso.inicio == pytest.approx(4, abs=1)
    # Desaparece en el segundo 30 y el aviso termina poco después.
    assert trafico.correr(20, {7: averiado} | pasan, 20) == [("parado", 7, False)]
    assert aviso.fin == pytest.approx(30, abs=0.5)


def test_el_aviso_termina_cuando_arranca():
    trafico = Trafico()
    parado = {7: lambda t: (8.2, 10 + max(0, t - 15) * 4, 0)}
    assert trafico.correr(14, parado) == [("parado", 7, True)]
    assert trafico.correr(4, parado, 14) == [("parado", 7, False)]


def test_sigue_parado_aunque_el_seguimiento_le_cambie_el_id():
    trafico = Trafico()
    trafico.correr(8, {7: lambda t: (8.2, 20, 0)})
    assert trafico.correr(30, {}, 8, ocultos=[(8.4, 20.5)]) == [("parado", 7, True)]
    # Y si el nuevo ID llega a mostrarse, no se avisa dos veces.
    assert trafico.correr(10, {8: lambda t: (8.4, 20.5, 0)}, 38, [(8.4, 20.5)]) == [
        ("parado", 7, True)
    ]


def test_parado_en_el_arcen_es_un_solo_aviso():
    trafico = Trafico()
    avisos = trafico.correr(15, {7: lambda t: (23.2, max(12, 30 - 6 * t), 0)})
    assert avisos == [("arcen", 7, False), ("parado", 7, True)]
    assert trafico.vigilante.avisos[1].en_arcen
    assert trafico.vigilante.avisos[1].carril is None


@pytest.mark.parametrize("ritmo", [1.0, 0.56])
@pytest.mark.parametrize(
    ("x", "kmh", "desde"), [(CARRIL[2], -70, LARGO), (CARRIL[4], 70, 0), (CARRIL[3], 20, 0)]
)
def test_sentido_contrario(ritmo, x, kmh, desde):
    avisos = Trafico(ritmo=ritmo).correr(20, {7: marcha(x, kmh, 5, desde)} | normal())
    assert avisos == [("sentido_contrario", 7, False)]


def test_un_salto_del_seguimiento_no_es_sentido_contrario():
    # Un ID que pasa del coche de delante al de detrás retrocede de golpe.
    def salta(t):
        return (8.2, 2 + 19 * t - (18 if t > 1 else 0), 70)

    assert Trafico().correr(3, {7: salta}) == []


def test_reaparecer_mas_atras_no_es_sentido_contrario():
    def reaparece(t):
        return None if 1 < t < 1.8 else (8.2, (5 if t <= 1 else -20) + 19 * t, 70)

    assert Trafico().correr(3, {7: reaparece}) == []


@pytest.mark.parametrize(("x", "kmh", "desde"), [(5.2, 60, 0), (23.2, -60, LARGO)])
def test_circular_por_el_arcen(x, kmh, desde):
    trafico = Trafico()
    assert trafico.correr(12, {7: marcha(x, kmh, 1, desde)} | normal()) == [("arcen", 7, False)]


def cola(ids, x, kmh, metros=8):
    """Una fila que avanza sin fin: cuando uno sale del tramo entra otro."""
    largo = metros * len(ids)
    return {
        i: lambda t, n=n: (x, (n * metros + t * kmh / 3.6) % largo, kmh) for n, i in enumerate(ids)
    }


def test_atasco_solo_en_un_sentido():
    trafico = Trafico()
    lentos = cola(range(1, 7), CARRIL[1], 9) | cola(range(11, 17), CARRIL[2], 9)
    otros = {i: c for i, c in normal().items() if i % 4 > 1}
    assert trafico.correr(8, lentos | otros) == []
    assert trafico.correr(30, lentos | otros, 8) == [("atasco", None, True)]
    assert trafico.vigilante.avisos[0].se_acerca is True
    # La cola se deshace y vuelven a pasar a 70.
    assert trafico.correr(60, normal(), 38) == [("atasco", None, False)]


def test_un_atasco_detenido_no_avisa_de_cada_vehiculo():
    trafico = Trafico()
    quietos = cola(range(1, 5), CARRIL[1], 0) | cola(range(11, 15), CARRIL[2], 0)
    assert trafico.correr(60, quietos) == [("atasco", None, True)]


def test_sin_datos_de_los_carriles_solo_vigila_los_parados():
    basica = Calibracion(ESQUINAS, 25.5, 36)
    assert Vigilante(None).vigilados == ()
    trafico = Trafico(basica)
    assert trafico.vigilante.vigilados == ("parado",)
    avisos = trafico.correr(10, {7: lambda t: (8.2, 20, 0), 8: marcha(8.2, -20, 0, LARGO)})
    assert avisos == [("parado", 7, True)]


def test_no_acumula_memoria():
    trafico = Trafico()
    trafico.correr(120, normal(50))
    assert not trafico.vigilante._recorridos
    assert not trafico.vigilante._velocidades

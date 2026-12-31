"""Detecta situaciones peligrosas a partir de las posiciones en metros de los vehículos."""

from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import median
from typing import Literal

import numpy as np

from radar.carriles import carril_de
from radar.config import Calibracion

TipoAviso = Literal["parado", "sentido_contrario", "arcen", "atasco"]
Metros = tuple[float, float]

PARADO_S = 5.0
# La caja de un vehículo quieto tiembla, pero sin pasar de esto.
QUIETO_M = 1.0
# Otro ID a menos distancia es el mismo vehículo, que el seguimiento ha vuelto a numerar.
MISMO_SITIO_M = 3.0
CONTRARIO_S = 1.0
CONTRARIO_M = 8.0
# Lo que debe retroceder en cada cuarto del recorrido: un salto del seguimiento solo afecta a uno.
CONTRARIO_CUARTO_M = 1.0
# Tras un hueco más largo sin verlo, el ID puede haber pasado a otro vehículo: se empieza de nuevo.
HUECO_S = 0.5
ARCEN_S = 1.0
ATASCO_VEHICULOS = 4
ATASCO_KMH = 30.0
# Más alto que el anterior para que el aviso no aparezca y desaparezca sin parar.
FLUIDO_KMH = 40.0
ATASCO_VENTANA_S = 20.0
ATASCO_CONFIRMACION_S = 10.0
# Un vehículo puede taparse un momento sin que termine su aviso.
AUSENCIA_S = 5.0
POSICIONES_MINIMAS = 5
AVISOS_GUARDADOS = 50


@dataclass
class Aviso:
    numero: int
    tipo: TipoAviso
    # None en los atascos, que no son de un solo vehículo.
    vehiculo: int | None
    carril: int | None
    en_arcen: bool
    # None si la escena no dice hacia dónde va cada carril.
    se_acerca: bool | None
    # Segundos de la emisión. `fin` es None mientras sigue ocurriendo.
    inicio: float
    fin: float | None = None


class Vigilante:
    """Recibe las posiciones de cada fotograma y mantiene los avisos.

    Solo vigila el tramo calibrado. Lo que ya estaba parado al empezar no se avisa, porque no se
    distingue de una señal o una sombra.
    """

    def __init__(self, calibracion: Calibracion | None) -> None:
        self._limites = calibracion.limites_carriles_m if calibracion else None
        self._se_acercan = calibracion.carriles_se_acercan if calibracion else None
        self._arcenes = calibracion.arcenes_m if calibracion else None
        self._recorridos: dict[int, deque[tuple[float, float, float]]] = defaultdict(deque)
        self._velocidades: dict[int, tuple[float, float, bool]] = {}
        self._lentos_desde: dict[bool, float] = {}
        self._activos: dict[tuple[TipoAviso, int | bool], Aviso] = {}
        self._vistos: dict[tuple[TipoAviso, int | bool], float] = {}
        self._sitios: dict[int, Metros] = {}
        self._total = 0
        self.vigilados: tuple[TipoAviso, ...] = ()
        if calibracion:
            self.vigilados += ("parado",)
        if self._se_acercan:
            self.vigilados += ("sentido_contrario",)
        if self._arcenes:
            self.vigilados += ("arcen",)
        if self._se_acercan:
            self.vigilados += ("atasco",)
        # Del más antiguo al más reciente; incluye los terminados.
        self.avisos: deque[Aviso] = deque(maxlen=AVISOS_GUARDADOS)

    def actualizar(
        self,
        posiciones: Mapping[int, Metros],
        velocidades: Mapping[int, float],
        segundo: float,
        ocultos: Sequence[Metros] = (),
    ) -> None:
        """`ocultos` son los vehículos que el filtro de inmóviles no muestra.

        Si a uno parado lo tapa otro, vuelve con un ID nuevo que nunca se ha movido: sin ellos, el
        aviso terminaría con el vehículo todavía ahí.
        """
        for identificador, (x, y) in posiciones.items():
            recorrido = self._recorridos[identificador]
            recorrido.append((segundo, x, y))
            # Se conserva una posición anterior a la ventana para saber que la cubre entera.
            while len(recorrido) > 1 and segundo - recorrido[1][0] >= PARADO_S - 1e-6:
                recorrido.popleft()
            if self._se_acercan and identificador in velocidades:
                sentido = self._se_acerca(x)
                self._velocidades[identificador] = (segundo, velocidades[identificador], sentido)

        self._vigilar_atasco(segundo, [*posiciones.values(), *ocultos])
        for identificador, (x, _) in posiciones.items():
            recorrido = np.array(self._recorridos[identificador])
            self._vigilar_parado(identificador, recorrido, segundo)
            if self._se_acercan and self._va_al_reves(recorrido):
                self._avisar("sentido_contrario", identificador, x, segundo, segundo)
            # Parado en el arcén es un solo aviso, el de parado.
            parado = ("parado", identificador) in self._activos
            if self._arcenes and not parado and self._va_por_arcen(recorrido):
                self._avisar("arcen", identificador, x, segundo, segundo)
        for identificador, sitio in self._sitios.items():
            if any(_distancia(sitio, otro) < MISMO_SITIO_M for otro in ocultos):
                self._vistos["parado", identificador] = segundo
        self._terminar(segundo)

    def cortar(self, segundo: float) -> None:
        """La emisión se ha interrumpido: no se sabe si lo que ocurría sigue ocurriendo."""
        for aviso in self._activos.values():
            aviso.fin = segundo
        for memoria in (
            self._activos,
            self._vistos,
            self._sitios,
            self._recorridos,
            self._velocidades,
            self._lentos_desde,
        ):
            memoria.clear()

    def _se_acerca(self, x: float) -> bool:
        return self._se_acercan[carril_de(x, self._limites) - 1]

    def _en_arcen(self, x: float) -> bool:
        return self._arcenes is not None and not self._arcenes[0] <= x <= self._arcenes[1]

    def _vigilar_parado(self, identificador: int, recorrido: np.ndarray, segundo: float) -> None:
        clave = ("parado", identificador)
        if clave in self._activos:
            sitio = self._sitios[identificador]
            if _distancia(sitio, _centro(recorrido, segundo - 1)) < MISMO_SITIO_M:
                self._vistos[clave] = segundo
            else:
                self._cerrar(clave, segundo)
            return
        if segundo - recorrido[0, 0] < PARADO_S - 1e-6 or len(recorrido) < POSICIONES_MINIMAS:
            return
        centro = np.median(recorrido[:, 1:], axis=0)
        # Percentil y no máximo: una caja suelta mal medida no significa que se mueva.
        separacion = np.percentile(np.hypot(*(recorrido[:, 1:] - centro).T), 90)
        principio, final = recorrido[: len(recorrido) // 3], recorrido[-(len(recorrido) // 3) :]
        avance = np.median(final[:, 1:], axis=0) - np.median(principio[:, 1:], axis=0)
        if separacion > QUIETO_M or np.hypot(*avance) > QUIETO_M:
            return
        sitio = (float(centro[0]), float(centro[1]))
        if any(_distancia(sitio, otro) < MISMO_SITIO_M for otro in self._sitios.values()):
            return
        # En un atasco todos se paran: no se avisa de cada uno.
        if self._se_acercan and not self._en_arcen(sitio[0]):
            sentido = self._se_acerca(sitio[0])
            lentos = [v for _, v, s in self._velocidades.values() if s == sentido]
            if ("atasco", sentido) in self._activos or _hay_atasco(lentos):
                return
        self._sitios[identificador] = sitio
        self._cerrar(("arcen", identificador), segundo)
        self._avisar("parado", identificador, sitio[0], float(recorrido[0, 0]), segundo)

    def _va_al_reves(self, recorrido: np.ndarray) -> bool:
        huecos = np.flatnonzero(np.diff(recorrido[:, 0]) > HUECO_S)
        if len(huecos):
            recorrido = recorrido[huecos[-1] + 1 :]
        if len(recorrido) < POSICIONES_MINIMAS or np.ptp(recorrido[:, 0]) < CONTRARIO_S - 1e-6:
            return False
        sentidos = {self._se_acerca(x) for x in recorrido[:, 1]}
        if len(sentidos) > 1:
            return False
        # La distancia crece hacia la cámara.
        y = recorrido[:, 2] if sentidos.pop() else -recorrido[:, 2]
        cortes = np.linspace(recorrido[0, 0], recorrido[-1, 0], 5)
        cuartos = np.diff(np.interp(cortes, recorrido[:, 0], y))
        return bool(cuartos.sum() < -CONTRARIO_M and (cuartos < -CONTRARIO_CUARTO_M).all())

    def _va_por_arcen(self, recorrido: np.ndarray) -> bool:
        fin = recorrido[-1, 0]
        reciente = recorrido[recorrido[:, 0] >= fin - ARCEN_S - 0.1]
        if len(reciente) < POSICIONES_MINIMAS or np.ptp(reciente[:, 0]) < ARCEN_S - 0.1:
            return False
        izquierda, derecha = self._arcenes
        x = reciente[:, 1]
        return bool((x < izquierda).mean() > 0.9 or (x > derecha).mean() > 0.9)

    def _vigilar_atasco(self, segundo: float, presentes: Sequence[Metros]) -> None:
        if not self._se_acercan:
            return
        caducados = [
            i for i, (s, _, _) in self._velocidades.items() if segundo - s > ATASCO_VENTANA_S
        ]
        for identificador in caducados:
            del self._velocidades[identificador]
        for sentido in set(self._se_acercan):
            clave = ("atasco", sentido)
            velocidades = [v for _, v, s in self._velocidades.values() if s == sentido]
            if clave in self._activos:
                if any(self._se_acerca(x) == sentido for x, _ in presentes):
                    self._vistos[clave] = segundo
                if velocidades and median(velocidades) > FLUIDO_KMH:
                    self._cerrar(clave, segundo)
            elif not _hay_atasco(velocidades):
                self._lentos_desde.pop(sentido, None)
            else:
                desde = self._lentos_desde.setdefault(sentido, segundo)
                if segundo - desde >= ATASCO_CONFIRMACION_S - 1e-6:
                    self._anadir(clave, Aviso(0, "atasco", None, None, False, sentido, desde))
                    self._vistos[clave] = segundo
                    del self._lentos_desde[sentido]

    def _avisar(
        self, tipo: TipoAviso, identificador: int, x: float, inicio: float, segundo: float
    ) -> None:
        clave = (tipo, identificador)
        self._vistos[clave] = segundo
        if clave in self._activos:
            return
        en_arcen = self._en_arcen(x)
        carril = carril_de(x, self._limites) if self._limites and not en_arcen else None
        sentido = self._se_acerca(x) if self._se_acercan else None
        self._anadir(clave, Aviso(0, tipo, identificador, carril, en_arcen, sentido, inicio))

    def _anadir(self, clave: tuple[TipoAviso, int | bool], aviso: Aviso) -> None:
        self._total += 1
        aviso.numero = self._total
        self._activos[clave] = aviso
        self.avisos.append(aviso)

    def _cerrar(self, clave: tuple[TipoAviso, int | bool], segundo: float) -> None:
        if aviso := self._activos.pop(clave, None):
            aviso.fin = segundo
            self._vistos.pop(clave, None)
            if clave[0] == "parado":
                self._sitios.pop(clave[1], None)

    def _terminar(self, segundo: float) -> None:
        for clave in list(self._activos):
            espera = ATASCO_VENTANA_S if clave[0] == "atasco" else AUSENCIA_S
            if segundo - self._vistos[clave] > espera:
                self._cerrar(clave, self._vistos[clave])
        for identificador in [
            i for i, r in self._recorridos.items() if segundo - r[-1][0] > AUSENCIA_S
        ]:
            del self._recorridos[identificador]


def _hay_atasco(velocidades: Sequence[float]) -> bool:
    return len(velocidades) >= ATASCO_VEHICULOS and median(velocidades) < ATASCO_KMH


def _centro(recorrido: np.ndarray, desde: float) -> Metros:
    x, y = np.median(recorrido[recorrido[:, 0] >= desde, 1:], axis=0)
    return float(x), float(y)


def _distancia(a: Metros, b: Metros) -> float:
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))

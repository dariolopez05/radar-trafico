"""Ventana para marcar con el ratón la zona de calzada y la línea de conteo."""

import math

import cv2
import numpy as np

from radar.config import ErrorEscena, Escena, Linea, Punto, comprobar_linea, comprobar_zona

ANCHO_VENTANA = 1280
ALTO_VENTANA = 680
# Un clic a esta distancia del borde se pega a él: es difícil acertar el último píxel.
IMAN_BORDE = 12

_ENTER = (10, 13)
_ESCAPE = 27
_VERDE = (120, 230, 80)
_AMARILLO = (0, 220, 255)


class Trazado:
    """Los puntos marcados, sin depender de la ventana para poder probarlo."""

    def __init__(self, resolucion: tuple[int, int]) -> None:
        self.resolucion = resolucion
        self.zona: list[Punto] = []
        self.linea: list[Punto] = []
        self.zona_cerrada = False
        self.aviso = ""

    @property
    def completo(self) -> bool:
        return self.zona_cerrada and len(self.linea) == 2

    @property
    def ayuda(self) -> str:
        if self.aviso:
            return self.aviso
        if not self.zona_cerrada:
            return "1/2 Marca el contorno de la calzada. Enter: cerrar zona"
        if not self.completo:
            return "2/2 Marca los dos extremos de la línea de conteo"
        return "Listo. Enter: guardar"

    def anadir(self, x: float, y: float, iman: float = 0) -> None:
        self.aviso = ""
        punto = tuple(
            0 if valor <= iman else limite if valor >= limite - 1 - iman else round(valor)
            for valor, limite in zip((x, y), self.resolucion, strict=True)
        )
        if not self.zona_cerrada:
            if punto not in self.zona:
                self.zona.append(punto)
        elif len(self.linea) < 2 and (not self.linea or math.dist(punto, self.linea[0]) >= 10):
            self.linea.append(punto)

    def deshacer(self) -> None:
        self.aviso = ""
        if self.linea:
            self.linea.pop()
        elif self.zona_cerrada:
            self.zona_cerrada = False
        elif self.zona:
            self.zona.pop()

    def confirmar(self) -> bool:
        """Cierra la zona si ya tiene forma y devuelve True cuando todo está completo."""
        try:
            if self.completo:
                comprobar_linea(*self.linea, self.zona)
                return True
            if len(self.zona) >= 3:
                comprobar_zona(self.zona)
                self.zona_cerrada = True
        except ErrorEscena as error:
            # Se muestra en la ventana para poder corregirlo sin empezar de nuevo.
            self.aviso = str(error)
        return False

    def crear_escena(self, nombre: str) -> Escena:
        (x1, y1), (x2, y2) = self.linea
        # Se fija el orden de los extremos para que los nombres de los sentidos sean correctos
        # sin importar por qué lado se empezó a dibujar.
        if abs(x2 - x1) >= abs(y2 - y1):
            inicio, fin = sorted(self.linea)
            sentidos = ("se aleja", "se acerca")
        else:
            inicio, fin = sorted(self.linea, key=lambda p: p[1])
            sentidos = ("hacia la derecha", "hacia la izquierda")
        linea = Linea("principal", inicio, fin, sentidos)
        return Escena(nombre, self.resolucion, tuple(self.zona), (linea,))


def elegir_puntos(fotograma: np.ndarray, nombre: str) -> Escena:
    """Abre la ventana y espera a que se marque todo. No guarda ninguna imagen."""
    alto, ancho = fotograma.shape[:2]
    escala = min(1.0, ANCHO_VENTANA / ancho, ALTO_VENTANA / alto)
    fondo = cv2.resize(fotograma, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)
    trazado = Trazado((ancho, alto))

    def al_usar_raton(evento: int, x: int, y: int, *_: object) -> None:
        if evento == cv2.EVENT_LBUTTONDOWN:
            trazado.anadir(x / escala, y / escala, IMAN_BORDE / escala)
        elif evento == cv2.EVENT_RBUTTONDOWN:
            trazado.deshacer()

    ventana = "Radar - escena"
    cv2.namedWindow(ventana, cv2.WINDOW_AUTOSIZE)
    try:
        cv2.setMouseCallback(ventana, al_usar_raton)
        while True:
            cv2.imshow(ventana, _pintar(fondo, trazado, escala))
            tecla = cv2.waitKey(30) & 0xFF
            if tecla in _ENTER and trazado.confirmar():
                return trazado.crear_escena(nombre)
            cerrada = cv2.getWindowProperty(ventana, cv2.WND_PROP_VISIBLE) < 1
            if tecla == _ESCAPE or cerrada:
                raise ErrorEscena("Edición cancelada; no se ha guardado nada")
    finally:
        cv2.destroyAllWindows()


def _pintar(fondo: np.ndarray, trazado: Trazado, escala: float) -> np.ndarray:
    imagen = fondo.copy()
    for puntos, cerrada, color in (
        (trazado.zona, trazado.zona_cerrada, _VERDE),
        (trazado.linea, False, _AMARILLO),
    ):
        if not puntos:
            continue
        reducidos = np.round(np.array(puntos) * escala).astype(np.int32)
        cv2.polylines(imagen, [reducidos], cerrada, color, 2, cv2.LINE_AA)
        for x, y in reducidos.tolist():
            cv2.circle(imagen, (x, y), 5, color, -1, cv2.LINE_AA)
    cv2.rectangle(imagen, (0, 0), (imagen.shape[1], 34), (30, 30, 30), -1)
    texto = f"{trazado.ayuda} | Clic derecho: deshacer | Esc: salir"
    cv2.putText(
        imagen, texto, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA
    )
    return imagen

"""Pinta máscaras, contornos, estelas, etiquetas y el marcador del conteo."""

from collections import Counter
from collections.abc import Mapping

import cv2
import numpy as np
import supervision as sv

from radar.config import Escena
from radar.detector import CLASES

_BLANCO = (255, 255, 255)
_VERDE = (120, 230, 80)
_AMARILLO = (0, 220, 255)


class Dibujante:
    def __init__(self, resolucion: tuple[int, int], fps: float, letra: float = 0.45) -> None:
        grosor = sv.calculate_optimal_line_thickness(resolucion)
        # El color depende del ID, así que un vehículo conserva el suyo todo el vídeo.
        por_id = sv.ColorLookup.TRACK
        self._mascara = sv.MaskAnnotator(opacity=0.45, color_lookup=por_id)
        self._contorno = sv.PolygonAnnotator(thickness=max(1, grosor // 2), color_lookup=por_id)
        self._estela = sv.TraceAnnotator(
            thickness=grosor,
            trace_length=round(fps * 1.5),
            position=sv.Position.BOTTOM_CENTER,
            color_lookup=por_id,
        )
        self._etiqueta = sv.LabelAnnotator(
            text_scale=sv.calculate_optimal_text_scale(resolucion) * letra,
            text_thickness=max(1, round(letra * 2)),
            text_padding=3,
            color_lookup=por_id,
        )

    def dibujar(
        self,
        fotograma: np.ndarray,
        vehiculos: sv.Detections,
        velocidades: Mapping[int, float] | None = None,
    ) -> np.ndarray:
        """Modifica el fotograma recibido y lo devuelve."""
        velocidades = velocidades or {}
        etiquetas = [
            f"#{identificador} {CLASES[int(clase)]}"
            + (f" {velocidades[i]:.0f} km/h" if (i := int(identificador)) in velocidades else "")
            for identificador, clase in zip(vehiculos.tracker_id, vehiculos.class_id, strict=True)
        ]
        fotograma = self._estela.annotate(fotograma, vehiculos)
        fotograma = self._mascara.annotate(fotograma, vehiculos)
        fotograma = self._contorno.annotate(fotograma, vehiculos)
        return self._etiqueta.annotate(fotograma, vehiculos, etiquetas)


def _cantidad(numero: int, tipo: str) -> str:
    if numero == 1:
        return f"1 {tipo}"
    plural = {"camión": "camiones", "autobús": "autobuses"}.get(tipo, f"{tipo}s")
    return f"{numero} {plural}"


class DibujanteConteo:
    """Pinta la zona, las líneas y los totales."""

    def __init__(
        self, escena: Escena, resolucion: tuple[int, int], fps: float, margen_superior: int = 0
    ) -> None:
        self._escena = escena
        self._margen_superior = margen_superior
        self._zona = np.array(escena.zona, dtype=np.int32)
        self._unidad = min(resolucion) / 1080
        self._grosor = max(1, round(3 * self._unidad))
        self._duracion_aviso = max(1, round(fps * 0.4))
        self._avisos: dict[str, int] = {}

    def dibujar(
        self,
        fotograma: np.ndarray,
        totales: Mapping[tuple[str, str], Counter[int]],
        lineas_cruzadas: set[str],
    ) -> np.ndarray:
        """Modifica el fotograma recibido y lo devuelve."""
        cv2.polylines(fotograma, [self._zona], True, _VERDE, max(1, self._grosor // 2), cv2.LINE_AA)
        for linea in self._escena.lineas:
            if linea.nombre in lineas_cruzadas:
                self._avisos[linea.nombre] = self._duracion_aviso
            pendiente = self._avisos.get(linea.nombre, 0)
            # La línea se ilumina al contar, para poder comprobar los cruces a ojo.
            color = _AMARILLO if pendiente else _BLANCO
            grosor = self._grosor * (2 if pendiente else 1)
            cv2.line(fotograma, linea.inicio, linea.fin, color, grosor, cv2.LINE_AA)
            self._avisos[linea.nombre] = max(0, pendiente - 1)
        return self._marcador(fotograma, totales)

    def _marcador(
        self, fotograma: np.ndarray, totales: Mapping[tuple[str, str], Counter[int]]
    ) -> np.ndarray:
        varias = len(self._escena.lineas) > 1
        filas = []
        for (linea, sentido), tipos in totales.items():
            detalle = ", ".join(_cantidad(n, CLASES[tipo]) for tipo, n in tipos.most_common())
            nombre = f"{linea}, {sentido}" if varias else sentido
            filas.append(f"{nombre}: {tipos.total()}" + (f" ({detalle})" if detalle else ""))

        if self._escena.calibracion:
            # El aviso va en la imagen para que acompañe al vídeo si se comparte.
            filas.append("velocidad estimada, sin validar")

        letra, escala = cv2.FONT_HERSHEY_SIMPLEX, 0.9 * self._unidad
        trazo = max(1, round(2 * self._unidad))
        margen, paso = round(16 * self._unidad), round(40 * self._unidad)
        ancho = max(cv2.getTextSize(fila, letra, escala, trazo)[0][0] for fila in filas)
        arriba = margen + self._margen_superior
        esquina = (margen * 3 + ancho, arriba + margen + paso * len(filas))
        # Fondo semitransparente: el recorte es una vista y modifica el fotograma.
        fondo = fotograma[arriba : esquina[1], margen : esquina[0]]
        fondo[:] = (fondo * 0.3).astype(np.uint8)
        for i, fila in enumerate(filas):
            posicion = (margen * 2, arriba + round(paso * (i + 0.85)))
            cv2.putText(fotograma, fila, posicion, letra, escala, _BLANCO, trazo, cv2.LINE_AA)
        return fotograma

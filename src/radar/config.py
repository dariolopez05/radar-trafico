"""Lee, valida y guarda la escena: qué zona y qué líneas se usan en cada cámara."""

import json
import math
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

Punto = tuple[int, int]


class ErrorEscena(Exception):
    """La escena no se puede usar; el mensaje explica qué hay que corregir."""


@dataclass(frozen=True)
class Linea:
    nombre: str
    inicio: Punto
    fin: Punto
    # Yendo de inicio a fin: primero el cruce hacia la izquierda y después hacia la derecha.
    # En una línea dibujada de izquierda a derecha, hacia arriba y hacia abajo.
    sentidos: tuple[str, str]


@dataclass(frozen=True)
class Calibracion:
    """Un rectángulo de calzada de medidas conocidas y sus esquinas en la imagen."""

    # Lejos izquierda, lejos derecha, cerca derecha y cerca izquierda.
    puntos_imagen: tuple[tuple[float, float], ...]
    ancho_m: float
    largo_m: float
    # Metros, desde la izquierda, donde acaba cada carril. Sin ellos se deducen del tráfico.
    limites_carriles_m: tuple[float, ...] | None = None
    # Uno por carril: si su tráfico viene hacia la cámara. Hace falta para avisar de quien va en
    # sentido contrario y de los atascos.
    carriles_se_acercan: tuple[bool, ...] | None = None
    # Metros donde acaba el arcén izquierdo y empieza el derecho, medidos como los carriles: por
    # donde apoya la caja del vehículo, no por la línea pintada.
    arcenes_m: tuple[float, float] | None = None


@dataclass(frozen=True)
class Escena:
    nombre: str
    resolucion: tuple[int, int]
    zona: tuple[Punto, ...]
    lineas: tuple[Linea, ...]
    # Sin ella se cuenta, pero no se mide la velocidad.
    calibracion: Calibracion | None = None
    # El límite de velocidad de la vía, si se conoce.
    limite_kmh: int | None = None

    def comprobar_resolucion(self, resolucion: tuple[int, int]) -> None:
        """Los puntos están en píxeles: con otra resolución caerían en otro sitio."""
        if resolucion != self.resolucion:
            raise ErrorEscena(
                f"La escena «{self.nombre}» es para vídeos de {_medidas(self.resolucion)} "
                f"y este mide {_medidas(resolucion)}"
            )


def comprobar_zona(zona: Sequence[Punto]) -> None:
    """Un contorno cruzado deja trozos de calzada fuera sin que se note en el resultado."""
    lados = list(zip(zona, [*zona[1:], zona[0]], strict=True))
    for i, lado in enumerate(lados):
        for otro in lados[i + 1 :]:
            if _se_cruzan(*lado, *otro):
                raise ErrorEscena("El contorno de la zona se cruza: marca los puntos en orden")
    if cv2.contourArea(np.array(zona, dtype=np.float32)) < 100:
        raise ErrorEscena("La zona no encierra ninguna superficie")


def comprobar_linea(inicio: Punto, fin: Punto, zona: Sequence[Punto]) -> None:
    """Una línea que no pasa por la zona contaría siempre cero."""
    contorno = np.array(zona, dtype=np.float32)
    tramo = np.linspace(inicio, fin, 200)
    if not any(cv2.pointPolygonTest(contorno, (float(x), float(y)), False) > 0 for x, y in tramo):
        raise ErrorEscena("La línea no pasa por la zona de calzada")


def _se_cruzan(a: Punto, b: Punto, c: Punto, d: Punto) -> bool:
    def lado(p: Punto, q: Punto, r: Punto) -> int:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return lado(a, b, c) * lado(a, b, d) < 0 and lado(c, d, a) * lado(c, d, b) < 0


def cargar_escena(ruta: Path) -> Escena:
    try:
        # utf-8-sig acepta también los archivos guardados con el Bloc de notas.
        datos = tomllib.loads(ruta.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as error:
        raise ErrorEscena(f"No se puede leer la escena {ruta}: {error}") from error
    except tomllib.TOMLDecodeError as error:
        raise ErrorEscena(f"{ruta} no es un TOML válido: {error}") from error
    try:
        return _validar(datos)
    except ErrorEscena as error:
        raise ErrorEscena(f"{ruta}: {error}") from error


def guardar_escena(escena: Escena, ruta: Path) -> None:
    def texto(valor: str) -> str:
        # Las cadenas JSON son también cadenas TOML válidas.
        return json.dumps(valor, ensure_ascii=False)

    def puntos(valores: tuple[tuple[float, float], ...]) -> str:
        return ", ".join(f"[{x}, {y}]" for x, y in valores)

    partes = [
        f"nombre = {texto(escena.nombre)}",
        f"resolucion = [{escena.resolucion[0]}, {escena.resolucion[1]}]",
        *([f"limite_kmh = {escena.limite_kmh}"] if escena.limite_kmh else []),
        "# Contorno de la calzada. Lo que queda fuera no se muestra ni se cuenta.",
        f"zona = [{puntos(escena.zona)}]",
    ]
    for linea in escena.lineas:
        partes += [
            "",
            "[[lineas]]",
            f"nombre = {texto(linea.nombre)}",
            f"inicio = [{linea.inicio[0]}, {linea.inicio[1]}]",
            f"fin = [{linea.fin[0]}, {linea.fin[1]}]",
            "# Yendo de inicio a fin: cruce hacia la izquierda y cruce hacia la derecha.",
            f"sentidos = [{texto(linea.sentidos[0])}, {texto(linea.sentidos[1])}]",
        ]
    if medidas := escena.calibracion:
        partes += [
            "",
            "# Rectángulo de calzada de medidas conocidas: lejos izquierda, lejos derecha,",
            "# cerca derecha y cerca izquierda.",
            "[calibracion]",
            f"puntos_imagen = [{puntos(medidas.puntos_imagen)}]",
            f"ancho_m = {medidas.ancho_m}",
            f"largo_m = {medidas.largo_m}",
        ]
        if medidas.limites_carriles_m is not None:
            partes.append(f"limites_carriles_m = {list(medidas.limites_carriles_m)}")
        if medidas.carriles_se_acercan is not None:
            valores = ", ".join(str(v).lower() for v in medidas.carriles_se_acercan)
            partes.append(f"carriles_se_acercan = [{valores}]")
        if medidas.arcenes_m is not None:
            partes.append(f"arcenes_m = {list(medidas.arcenes_m)}")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(partes) + "\n", encoding="utf-8")


def _validar(datos: dict[str, Any]) -> Escena:
    claves = {"nombre", "resolucion", "zona", "lineas", "calibracion", "limite_kmh"}
    _solo_claves(datos, claves, "la escena")
    resolucion = _pareja(datos.get("resolucion"), "resolucion")
    if min(resolucion) < 1:
        raise ErrorEscena("«resolucion» debe ser [ancho, alto] en píxeles")

    zona = datos.get("zona")
    if not isinstance(zona, list) or len(zona) < 3:
        raise ErrorEscena("«zona» necesita al menos 3 puntos")
    puntos = tuple(_punto(p, f"zona, punto {i}", resolucion) for i, p in enumerate(zona, 1))
    if len(set(puntos)) < 3:
        raise ErrorEscena("«zona» necesita al menos 3 puntos distintos")

    comprobar_zona(puntos)

    lineas = datos.get("lineas")
    if not isinstance(lineas, list) or not lineas:
        raise ErrorEscena("Falta al menos una línea: añade un bloque [[lineas]]")
    validadas = tuple(_linea(valor, i, resolucion) for i, valor in enumerate(lineas, 1))
    if len({linea.nombre for linea in validadas}) < len(validadas):
        raise ErrorEscena("Hay dos líneas con el mismo nombre")
    for linea in validadas:
        try:
            comprobar_linea(linea.inicio, linea.fin, puntos)
        except ErrorEscena as error:
            raise ErrorEscena(f"«{linea.nombre}»: {error}") from error
    calibracion = _calibracion(datos["calibracion"], resolucion) if "calibracion" in datos else None
    limite = datos.get("limite_kmh")
    if limite is not None and (type(limite) is not int or limite <= 0):
        raise ErrorEscena("«limite_kmh» debe ser un número entero mayor que cero")
    nombre = _texto(datos.get("nombre"), "nombre")
    return Escena(nombre, resolucion, puntos, validadas, calibracion, limite)


def _linea(valor: Any, numero: int, resolucion: tuple[int, int]) -> Linea:
    donde = f"línea {numero}"
    if not isinstance(valor, dict):
        raise ErrorEscena(f"La {donde} debe ser un bloque [[lineas]]")
    _solo_claves(valor, {"nombre", "inicio", "fin", "sentidos"}, f"la {donde}")
    inicio = _punto(valor.get("inicio"), f"{donde}, inicio", resolucion)
    fin = _punto(valor.get("fin"), f"{donde}, fin", resolucion)
    if math.dist(inicio, fin) < 10:
        raise ErrorEscena(f"La {donde} es demasiado corta")
    sentidos = valor.get("sentidos")
    if not isinstance(sentidos, list) or len(sentidos) != 2:
        raise ErrorEscena(f"La {donde} necesita dos «sentidos»")
    primero, segundo = (_texto(s, f"{donde}, sentidos") for s in sentidos)
    if primero == segundo:
        raise ErrorEscena(f"Los dos sentidos de la {donde} se llaman igual")
    return Linea(_texto(valor.get("nombre"), f"{donde}, nombre"), inicio, fin, (primero, segundo))


def _calibracion(valor: Any, resolucion: tuple[int, int]) -> Calibracion:
    if not isinstance(valor, dict):
        raise ErrorEscena("La calibración debe ser un bloque [calibracion]")
    claves = {"puntos_imagen", "ancho_m", "largo_m", "limites_carriles_m"}
    claves |= {"carriles_se_acercan", "arcenes_m"}
    _solo_claves(valor, claves, "la calibración")
    puntos = valor.get("puntos_imagen")
    if not isinstance(puntos, list) or len(puntos) != 4:
        raise ErrorEscena("«puntos_imagen» necesita exactamente 4 puntos")
    esquinas = []
    for i, punto in enumerate(puntos, 1):
        if not isinstance(punto, list) or len(punto) != 2 or not all(map(_es_numero, punto)):
            raise ErrorEscena(f"«puntos_imagen», punto {i}, debe tener dos números")
        x, y = float(punto[0]), float(punto[1])
        if not (0 <= x <= resolucion[0] and 0 <= y <= resolucion[1]):
            raise ErrorEscena(f"«puntos_imagen», punto {i}, queda fuera de la imagen")
        esquinas.append((x, y))
    # Un rectángulo visto en perspectiva siempre es convexo. Si no lo es, hay puntos
    # desordenados o alineados y los metros no tendrían sentido.
    contorno = np.array(esquinas, dtype=np.float32)
    superficie = cv2.contourArea(contorno)
    menor = min(cv2.contourArea(np.delete(contorno, i, axis=0)) for i in range(4))
    if not cv2.isContourConvex(contorno) or superficie < 100 or menor < superficie / 100:
        raise ErrorEscena("«puntos_imagen» no forma un rectángulo: marca las esquinas en orden")
    # Empezar por otra esquina intercambiaría ancho y largo sin que se notara.
    lejos, cerca = esquinas[:2], esquinas[2:]
    if max(y for _, y in lejos) >= min(y for _, y in cerca) or lejos[0][0] >= lejos[1][0]:
        raise ErrorEscena(
            "«puntos_imagen» debe ir en orden: lejos izquierda, lejos derecha, cerca derecha "
            "y cerca izquierda"
        )
    medidas = [valor.get("ancho_m"), valor.get("largo_m")]
    if not all(_es_numero(m) and m > 0 for m in medidas):
        raise ErrorEscena("«ancho_m» y «largo_m» deben ser metros mayores que cero")
    limites = valor.get("limites_carriles_m")
    if limites is not None:
        if not isinstance(limites, list) or not all(map(_es_numero, limites)):
            raise ErrorEscena("«limites_carriles_m» debe ser una lista de metros")
        if sorted(set(limites)) != limites:
            raise ErrorEscena("«limites_carriles_m» debe ir de menor a mayor")
        limites = tuple(map(float, limites))
    acercan = valor.get("carriles_se_acercan")
    if acercan is not None:
        if limites is None:
            raise ErrorEscena("«carriles_se_acercan» necesita también «limites_carriles_m»")
        if not isinstance(acercan, list) or any(type(v) is not bool for v in acercan):
            raise ErrorEscena("«carriles_se_acercan» debe ser una lista de true o false")
        if len(acercan) != len(limites) + 1:
            raise ErrorEscena(f"«carriles_se_acercan» necesita {len(limites) + 1} valores")
        acercan = tuple(acercan)
    arcenes = valor.get("arcenes_m")
    if arcenes is not None:
        if not isinstance(arcenes, list) or len(arcenes) != 2 or not all(map(_es_numero, arcenes)):
            raise ErrorEscena("«arcenes_m» debe tener dos números")
        if arcenes[0] >= arcenes[1]:
            raise ErrorEscena("«arcenes_m» debe ir de menor a mayor")
        arcenes = (float(arcenes[0]), float(arcenes[1]))
    ancho, largo = map(float, medidas)
    return Calibracion(tuple(esquinas), ancho, largo, limites, acercan, arcenes)


def _es_numero(valor: Any) -> bool:
    # TOML admite inf y nan, que darían velocidades absurdas sin avisar.
    return type(valor) in (int, float) and math.isfinite(valor)


def _solo_claves(datos: dict[str, Any], validas: set[str], donde: str) -> None:
    """Una errata como «linea» pasaría inadvertida si se ignorase lo desconocido."""
    if sobran := sorted(set(datos) - validas):
        raise ErrorEscena(f"No se reconoce {', '.join(f'«{s}»' for s in sobran)} en {donde}")


def _texto(valor: Any, donde: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ErrorEscena(f"Falta un texto en «{donde}»")
    return valor.strip()


def _pareja(valor: Any, donde: str) -> Punto:
    # type() y no isinstance(): en Python, true cuenta como entero.
    if not isinstance(valor, list) or len(valor) != 2 or any(type(v) is not int for v in valor):
        raise ErrorEscena(f"«{donde}» debe tener dos números enteros, por ejemplo [100, 600]")
    return valor[0], valor[1]


def _punto(valor: Any, donde: str, resolucion: tuple[int, int]) -> Punto:
    x, y = _pareja(valor, donde)
    # Se admite el borde exacto: las cajas de los vehículos cortados terminan ahí.
    if not (0 <= x <= resolucion[0] and 0 <= y <= resolucion[1]):
        raise ErrorEscena(f"«{donde}» queda fuera de la imagen de {_medidas(resolucion)}")
    return x, y


def _medidas(resolucion: tuple[int, int]) -> str:
    return f"{resolucion[0]}x{resolucion[1]}"

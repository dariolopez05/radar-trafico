"""Guarda cada análisis en SQLite para consultarlo sin repetirlo."""

import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING

import numpy as np

from radar.carriles import carril_de, separar_carriles
from radar.velocidad import perfil_velocidad

if TYPE_CHECKING:
    # Solo para los tipos: importarlo de verdad cargaría las librerías de visión.
    from radar.pipeline import Resumen

BASE_DATOS = Path("datos/radar.db")
# Menos que esto a lo ancho es temblor de la caja o circular pegado a la línea.
CAMBIO_MINIMO_M = 2.0
# Nadie se mueve a más de 288 km/h: es el seguimiento, que salta entre las partes de un vehículo
# largo o entre dos vehículos juntos.
SALTO_MAXIMO_M_S = 80.0

# Los instantes se guardan como número de fotograma, que es exacto; dividido entre los FPS del
# análisis da los segundos.
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS analisis (
    id INTEGER PRIMARY KEY,
    fecha TEXT NOT NULL,
    video TEXT NOT NULL,
    escena TEXT,
    modelo TEXT NOT NULL,
    fps REAL NOT NULL,
    fotogramas INTEGER NOT NULL,
    incompleto INTEGER NOT NULL,
    salida TEXT
);
CREATE TABLE IF NOT EXISTS vehiculos (
    analisis_id INTEGER NOT NULL REFERENCES analisis(id) ON DELETE CASCADE,
    id INTEGER NOT NULL,
    tipo TEXT NOT NULL,
    primer_fotograma INTEGER NOT NULL,
    ultimo_fotograma INTEGER NOT NULL,
    velocidad_kmh REAL,
    PRIMARY KEY (analisis_id, id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS cruces (
    id INTEGER PRIMARY KEY,
    analisis_id INTEGER NOT NULL,
    vehiculo_id INTEGER NOT NULL,
    linea TEXT NOT NULL,
    sentido TEXT NOT NULL,
    fotograma INTEGER NOT NULL,
    FOREIGN KEY (analisis_id, vehiculo_id)
        REFERENCES vehiculos(analisis_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS cruces_por_vehiculo ON cruces(analisis_id, vehiculo_id);
CREATE TABLE IF NOT EXISTS posiciones (
    analisis_id INTEGER NOT NULL,
    vehiculo_id INTEGER NOT NULL,
    fotograma INTEGER NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    x_m REAL,
    y_m REAL,
    PRIMARY KEY (analisis_id, vehiculo_id, fotograma),
    FOREIGN KEY (analisis_id, vehiculo_id)
        REFERENCES vehiculos(analisis_id, id) ON DELETE CASCADE
) WITHOUT ROWID;
"""


@dataclass(frozen=True)
class Analisis:
    id: int
    fecha: str
    video: str
    escena: str | None
    modelo: str
    fps: float
    fotogramas: int
    incompleto: bool
    # None si el archivo se ha sobrescrito con otro análisis.
    salida: str | None
    vehiculos: int
    cruces: int


@dataclass(frozen=True)
class CruceGuardado:
    """El paso de un vehículo por una línea, con todo lo que se sabe de él.

    Los datos en metros, el carril y la velocidad son None si la escena no está calibrada o si
    no hay medidas suficientes.
    """

    segundo: float
    vehiculo: int
    tipo: str
    linea: str
    sentido: str
    # Al salir del tramo medido. `carril_inicial` solo cambia si ha pasado de uno a otro.
    carril: int | None
    carril_inicial: int | None
    velocidad_kmh: float | None
    velocidad_minima: float | None
    velocidad_maxima: float | None
    # Metros recorridos dentro del tramo calibrado, el único donde se mide.
    recorrido_m: float | None
    aparece: float
    desaparece: float
    # Segundos desde que cruzó el anterior por el mismo carril y sentido.
    separacion_s: float | None
    # El seguimiento dio un salto imposible: sus medidas pueden mezclar dos vehículos.
    dudoso: bool


@dataclass(frozen=True)
class PuntoRecorrido:
    segundo: float
    # Píxeles del vídeo donde el vehículo apoya en la calzada.
    x: float
    y: float
    # Metros desde el comienzo del tramo medido.
    distancia_m: float | None
    velocidad_kmh: float | None


@dataclass(frozen=True)
class Situacion:
    vehiculo: int
    x: float
    y: float


@dataclass(frozen=True)
class Sentido:
    linea: str
    sentido: str
    tipos: Counter[str]
    # None si ninguno tiene una velocidad fiable.
    velocidad_mediana: float | None


class Almacen:
    def __init__(self, ruta: Path = BASE_DATOS) -> None:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self._ruta = ruta
        with self._conexion() as conexion:
            conexion.executescript(_ESQUEMA)
            columnas = {fila["name"] for fila in conexion.execute("PRAGMA table_info(analisis)")}
            if "salida" not in columnas:
                # Bases de datos creadas antes de guardar dónde está el vídeo analizado.
                conexion.execute("ALTER TABLE analisis ADD COLUMN salida TEXT")

    @contextmanager
    def _conexion(self) -> Iterator[sqlite3.Connection]:
        """Guarda todo al salir o, si algo falla, no guarda nada."""
        with closing(sqlite3.connect(self._ruta)) as conexion:
            # SQLite no comprueba las referencias entre tablas si no se le pide.
            conexion.execute("PRAGMA foreign_keys = ON")
            conexion.row_factory = sqlite3.Row
            with conexion:
                yield conexion

    def guardar(
        self,
        resumen: "Resumen",
        video: Path,
        escena: Path | None,
        modelo: str,
        salida: Path | None = None,
    ) -> int:
        """Añade un análisis nuevo y devuelve su número. Conserva los datos de los anteriores."""
        ruta_salida = salida.as_posix() if salida else None
        rangos: dict[int, tuple[int, int]] = {}
        for p in resumen.posiciones:
            primero, _ = rangos.get(p.identificador, (p.fotograma, 0))
            rangos[p.identificador] = (primero, p.fotograma)
        with self._conexion() as conexion:
            self._olvidar(conexion, ruta_salida)
            numero = conexion.execute(
                "INSERT INTO analisis (fecha, video, escena, modelo, fps, fotogramas, incompleto, "
                "salida) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                    video.as_posix(),
                    escena.as_posix() if escena else None,
                    modelo,
                    resumen.fps,
                    resumen.fotogramas,
                    resumen.incompleto,
                    ruta_salida,
                ),
            ).lastrowid
            conexion.executemany(
                "INSERT INTO vehiculos VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (numero, id_, tipo, *rangos[id_], resumen.velocidad_por_id.get(id_))
                    for id_, tipo in resumen.tipo_por_id.items()
                ],
            )
            conexion.executemany(
                "INSERT INTO cruces (analisis_id, vehiculo_id, linea, sentido, fotograma) "
                "VALUES (?, ?, ?, ?, ?)",
                [
                    (numero, c.identificador, c.linea, c.sentido, c.fotograma)
                    for c in resumen.cruces
                ],
            )
            conexion.executemany(
                "INSERT INTO posiciones VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (numero, p.identificador, p.fotograma, *p.pixeles, *(p.metros or (None, None)))
                    for p in resumen.posiciones
                ],
            )
        return numero

    def listar(self) -> list[Analisis]:
        with self._conexion() as conexion:
            filas = conexion.execute(
                "SELECT a.*, "
                "(SELECT COUNT(*) FROM vehiculos v WHERE v.analisis_id = a.id) AS vehiculos, "
                "(SELECT COUNT(*) FROM cruces c WHERE c.analisis_id = a.id) AS cruces "
                "FROM analisis a ORDER BY a.id"
            ).fetchall()
        return [Analisis(**{**fila, "incompleto": bool(fila["incompleto"])}) for fila in filas]

    def olvidar_video(self, salida: Path) -> None:
        """Se llama al sobrescribir un vídeo sin guardar un análisis nuevo."""
        with self._conexion() as conexion:
            self._olvidar(conexion, salida.as_posix())

    @staticmethod
    def _olvidar(conexion: sqlite3.Connection, salida: str | None) -> None:
        # El archivo ya contiene otra cosa: no corresponde al análisis que lo creó.
        conexion.execute("UPDATE analisis SET salida = NULL WHERE salida = ?", (salida,))

    def cruces(self, analisis: int) -> list[CruceGuardado]:
        """Todos los cruces por orden de llegada."""
        filas = sorted(self._cruces(analisis), key=lambda f: (f["fotograma"], f["vehiculo_id"]))
        # Solo los que cruzan: los demás no llegan a recorrer el tramo entero.
        cruzan = {fila["vehiculo_id"] for fila in filas}
        medidos: dict[int, list[tuple[float, float, float]]] = {}
        with self._conexion() as conexion:
            for p in conexion.execute(
                "SELECT p.vehiculo_id, p.fotograma / a.fps AS segundo, p.x_m, p.y_m "
                "FROM posiciones p JOIN analisis a ON a.id = p.analisis_id "
                "WHERE p.analisis_id = ? AND p.x_m IS NOT NULL "
                "ORDER BY p.vehiculo_id, p.fotograma",
                (analisis,),
            ):
                if p["vehiculo_id"] in cruzan:
                    medidos.setdefault(p["vehiculo_id"], []).append(
                        (p["segundo"], p["x_m"], p["y_m"])
                    )
        recorridos = {i: np.array(puntos) for i, puntos in medidos.items()}
        limites = separar_carriles([r[:, 1].mean() for r in recorridos.values()])
        resumenes = {i: _resumir(r, limites) for i, r in recorridos.items()}

        anteriores: dict[tuple[str, str, int], float] = {}
        cruces = []
        for f in filas:
            resumen = resumenes.get(f["vehiculo_id"], _SIN_MEDIDAS)
            segundo = f["fotograma"] / f["fps"]
            separacion = None
            if resumen.carril is not None:
                via = (f["linea"], f["sentido"], resumen.carril)
                if via in anteriores:
                    separacion = segundo - anteriores[via]
                anteriores[via] = segundo
            cruces.append(
                CruceGuardado(
                    segundo=segundo,
                    vehiculo=f["vehiculo_id"],
                    tipo=f["tipo"],
                    linea=f["linea"],
                    sentido=f["sentido"],
                    carril=resumen.carril,
                    carril_inicial=resumen.carril_inicial,
                    velocidad_kmh=f["velocidad_kmh"],
                    velocidad_minima=resumen.minima,
                    velocidad_maxima=resumen.maxima,
                    recorrido_m=resumen.recorrido_m,
                    aparece=f["primer_fotograma"] / f["fps"],
                    desaparece=f["ultimo_fotograma"] / f["fps"],
                    separacion_s=separacion,
                    dudoso=resumen.dudoso,
                )
            )
        return cruces

    def recorrido(self, analisis: int, vehiculo: int) -> list[PuntoRecorrido]:
        """Por dónde pasó un vehículo y a qué velocidad iba en cada instante."""
        with self._conexion() as conexion:
            filas = conexion.execute(
                "SELECT p.fotograma / a.fps AS segundo, p.x, p.y, p.x_m, p.y_m "
                "FROM posiciones p JOIN analisis a ON a.id = p.analisis_id "
                "WHERE p.analisis_id = ? AND p.vehiculo_id = ? ORDER BY p.fotograma",
                (analisis, vehiculo),
            ).fetchall()
        medidos = np.array(
            [(f["segundo"], f["x_m"], f["y_m"]) for f in filas if f["x_m"] is not None]
        ).reshape(-1, 3)
        velocidades = iter(perfil_velocidad(medidos))
        return [
            PuntoRecorrido(
                segundo=f["segundo"],
                x=f["x"],
                y=f["y"],
                distancia_m=f["y_m"],
                velocidad_kmh=next(velocidades) if f["x_m"] is not None else None,
            )
            for f in filas
        ]

    def situacion(self, analisis: int, segundo: float) -> list[Situacion]:
        """Dónde está cada vehículo en un instante del vídeo."""
        with self._conexion() as conexion:
            filas = conexion.execute(
                "SELECT p.vehiculo_id, p.x, p.y FROM posiciones p "
                "JOIN analisis a ON a.id = p.analisis_id "
                "WHERE p.analisis_id = ? AND p.fotograma = CAST(? * a.fps + 0.001 AS INTEGER)",
                (analisis, segundo),
            ).fetchall()
        return [Situacion(f["vehiculo_id"], f["x"], f["y"]) for f in filas]

    def por_sentido(self, analisis: int) -> list[Sentido]:
        grupos: dict[tuple[str, str], list[sqlite3.Row]] = {}
        for fila in self._cruces(analisis):
            grupos.setdefault((fila["linea"], fila["sentido"]), []).append(fila)
        return [
            Sentido(
                linea,
                sentido,
                Counter(f["tipo"] for f in filas),
                median(medidas)
                if (
                    medidas := [f["velocidad_kmh"] for f in filas if f["velocidad_kmh"] is not None]
                )
                else None,
            )
            for (linea, sentido), filas in grupos.items()
        ]

    def por_minuto(self, analisis: int) -> Counter[int]:
        """Cruces en cada minuto del vídeo; el primero es el 0."""
        return Counter(int(f["fotograma"] / f["fps"] // 60) for f in self._cruces(analisis))

    def _cruces(self, analisis: int) -> list[sqlite3.Row]:
        with self._conexion() as conexion:
            return conexion.execute(
                "SELECT c.vehiculo_id, c.linea, c.sentido, c.fotograma, v.tipo, v.velocidad_kmh, "
                "v.primer_fotograma, v.ultimo_fotograma, a.fps "
                "FROM cruces c JOIN analisis a ON a.id = c.analisis_id "
                "JOIN vehiculos v ON v.analisis_id = c.analisis_id AND v.id = c.vehiculo_id "
                "WHERE c.analisis_id = ? ORDER BY c.linea, c.sentido, c.fotograma",
                (analisis,),
            ).fetchall()


@dataclass(frozen=True)
class _Medidas:
    carril: int | None = None
    carril_inicial: int | None = None
    minima: float | None = None
    maxima: float | None = None
    recorrido_m: float | None = None
    dudoso: bool = False


_SIN_MEDIDAS = _Medidas()


def _resumir(recorrido: np.ndarray, limites: list[float] | None) -> _Medidas:
    pasos = np.diff(recorrido, axis=0)
    dudoso = bool((np.hypot(pasos[:, 1], pasos[:, 2]) > SALTO_MAXIMO_M_S * pasos[:, 0]).any())
    carril = inicial = None
    if limites is not None:
        carril = inicial = carril_de(recorrido[:, 1].mean(), limites)
        tercio = max(1, len(recorrido) // 3)
        x_inicio = float(np.median(recorrido[:tercio, 1]))
        x_fin = float(np.median(recorrido[-tercio:, 1]))
        # Quien circula pegado a la línea la pisa sin cambiar de carril.
        if not dudoso and abs(x_fin - x_inicio) >= CAMBIO_MINIMO_M:
            inicial, carril = carril_de(x_inicio, limites), carril_de(x_fin, limites)
    velocidades = [v for v in perfil_velocidad(recorrido) if v is not None]
    return _Medidas(
        carril=carril,
        carril_inicial=inicial,
        minima=min(velocidades, default=None),
        maxima=max(velocidades, default=None),
        recorrido_m=float(np.hypot(*(recorrido[-1, 1:] - recorrido[0, 1:]))),
        dudoso=dudoso,
    )

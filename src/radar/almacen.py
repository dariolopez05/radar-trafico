"""Guarda cada análisis en SQLite para consultarlo sin repetirlo."""

import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median

from radar.pipeline import Resumen

BASE_DATOS = Path("datos/radar.db")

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
    incompleto INTEGER NOT NULL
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
    vehiculos: int
    cruces: int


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

    @contextmanager
    def _conexion(self) -> Iterator[sqlite3.Connection]:
        """Guarda todo al salir o, si algo falla, no guarda nada."""
        with closing(sqlite3.connect(self._ruta)) as conexion:
            # SQLite no comprueba las referencias entre tablas si no se le pide.
            conexion.execute("PRAGMA foreign_keys = ON")
            conexion.row_factory = sqlite3.Row
            with conexion:
                yield conexion

    def guardar(self, resumen: Resumen, video: Path, escena: Path | None, modelo: str) -> int:
        """Añade un análisis nuevo y devuelve su número. No toca los anteriores."""
        rangos: dict[int, tuple[int, int]] = {}
        for p in resumen.posiciones:
            primero, _ = rangos.get(p.identificador, (p.fotograma, 0))
            rangos[p.identificador] = (primero, p.fotograma)
        with self._conexion() as conexion:
            numero = conexion.execute(
                "INSERT INTO analisis (fecha, video, escena, modelo, fps, fotogramas, incompleto) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                    video.as_posix(),
                    escena.as_posix() if escena else None,
                    modelo,
                    resumen.fps,
                    resumen.fotogramas,
                    resumen.incompleto,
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
                "SELECT c.linea, c.sentido, c.fotograma, v.tipo, v.velocidad_kmh, a.fps "
                "FROM cruces c JOIN analisis a ON a.id = c.analisis_id "
                "JOIN vehiculos v ON v.analisis_id = c.analisis_id AND v.id = c.vehiculo_id "
                "WHERE c.analisis_id = ? ORDER BY c.linea, c.sentido, c.fotograma",
                (analisis,),
            ).fetchall()

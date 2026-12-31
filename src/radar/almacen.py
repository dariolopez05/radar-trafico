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

from radar.carriles import asignar_carriles

if TYPE_CHECKING:
    # Solo para los tipos: importarlo de verdad cargaría las librerías de visión.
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
    segundo: float
    vehiculo: int
    tipo: str
    linea: str
    sentido: str
    # None si la escena no está calibrada o pasaron muy pocos vehículos.
    carril: int | None
    velocidad_kmh: float | None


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
        """Todos los cruces por orden de llegada, cada uno con su carril."""
        with self._conexion() as conexion:
            anchos = conexion.execute(
                "SELECT vehiculo_id, AVG(x_m) AS x FROM posiciones "
                "WHERE analisis_id = ? AND x_m IS NOT NULL GROUP BY vehiculo_id",
                (analisis,),
            ).fetchall()
        filas = self._cruces(analisis)
        # Solo los que cruzan: los demás no llegan a recorrer el tramo entero.
        cruzan = {fila["vehiculo_id"] for fila in filas}
        carriles = asignar_carriles(
            {a["vehiculo_id"]: a["x"] for a in anchos if a["vehiculo_id"] in cruzan}
        )
        return [
            CruceGuardado(
                segundo=f["fotograma"] / f["fps"],
                vehiculo=f["vehiculo_id"],
                tipo=f["tipo"],
                linea=f["linea"],
                sentido=f["sentido"],
                carril=carriles.get(f["vehiculo_id"]),
                velocidad_kmh=f["velocidad_kmh"],
            )
            for f in sorted(filas, key=lambda f: (f["fotograma"], f["vehiculo_id"]))
        ]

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
                "SELECT c.vehiculo_id, c.linea, c.sentido, c.fotograma, v.tipo, v.velocidad_kmh, a.fps "
                "FROM cruces c JOIN analisis a ON a.id = c.analisis_id "
                "JOIN vehiculos v ON v.analisis_id = c.analisis_id AND v.id = c.vehiculo_id "
                "WHERE c.analisis_id = ? ORDER BY c.linea, c.sentido, c.fotograma",
                (analisis,),
            ).fetchall()

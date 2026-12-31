"""Ejecuta los análisis en segundo plano, de uno en uno."""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

_registro = logging.getLogger(__name__)

Avance = Callable[[int, int | None], None]


class Ocupado(Exception):
    """Ya hay un análisis en marcha; dos a la vez agotarían la GPU."""


class _Cancelado(Exception):
    pass


@dataclass(frozen=True)
class Trabajo:
    video: str
    estado: Literal["en_marcha", "terminado", "cancelado", "error"] = "en_marcha"
    fotogramas: int = 0
    total: int | None = None
    analisis: int | None = None
    error: str | None = None


class Gestor:
    def __init__(self) -> None:
        self._candado = threading.Lock()
        self._cancelar = threading.Event()
        self._hilo: threading.Thread | None = None
        self._trabajo: Trabajo | None = None

    @property
    def trabajo(self) -> Trabajo | None:
        """El que está en marcha o, si no hay ninguno, el último."""
        return self._trabajo

    def iniciar(self, video: str, tarea: Callable[[Avance], int]) -> Trabajo:
        """Lanza `tarea`, que recibe a quién avisar del avance y devuelve el número de análisis."""
        with self._candado:
            if self._trabajo and self._trabajo.estado == "en_marcha":
                raise Ocupado
            self._cancelar.clear()
            trabajo = self._trabajo = Trabajo(video)
            self._hilo = threading.Thread(target=self._ejecutar, args=(tarea,), daemon=True)
            self._hilo.start()
            return trabajo

    def cancelar(self, espera: float | None = None) -> None:
        """Pide parar. El análisis se detiene en el siguiente fotograma y borra lo que llevaba."""
        self._cancelar.set()
        if self._hilo and espera is not None:
            self._hilo.join(espera)

    def _ejecutar(self, tarea: Callable[[Avance], int]) -> None:
        def avisar(hechos: int, total: int | None) -> None:
            if self._cancelar.is_set():
                raise _Cancelado
            self._cambiar(fotogramas=hechos, total=total)

        try:
            numero = tarea(avisar)
        except _Cancelado:
            self._cambiar(estado="cancelado")
        except Exception as error:  # noqa: BLE001 - cualquier fallo debe llegar al panel
            # El hilo no tiene a quién lanzar el error: se guarda para enseñarlo en el panel.
            _registro.exception("El análisis ha fallado")
            self._cambiar(estado="error", error=str(error) or type(error).__name__)
        else:
            self._cambiar(estado="terminado", analisis=numero)

    def _cambiar(self, **cambios: object) -> None:
        self._trabajo = replace(self._trabajo, **cambios)

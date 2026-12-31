"""Da a cada vehículo un ID estable a lo largo del vídeo."""

from collections import defaultdict

import numpy as np
import supervision as sv
from trackers import ByteTrackTracker


class Seguidor:
    def __init__(
        self, fps: float, confianza_nuevo: float = 0.45, segundos_oculto: float = 1
    ) -> None:
        # Los valores de fábrica (0,6 y 0,7) descartarían muchos vehículos lejanos.
        # Una detección dudosa puede prolongar un vehículo conocido, pero no crear otro.
        self._seguidor = ByteTrackTracker(
            frame_rate=fps,
            # La librería expresa la espera en fotogramas de un vídeo a 30 fps.
            lost_track_buffer=round(30 * segundos_oculto),
            track_activation_threshold=confianza_nuevo,
            high_conf_det_threshold=confianza_nuevo,
            minimum_consecutive_frames=3,
        )
        self._votos: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))

    def actualizar(self, vehiculos: sv.Detections, segundo: float | None = None) -> sv.Detections:
        """Devuelve solo los vehículos confirmados, con su ID y su tipo más votado.

        `segundo` hace falta si se saltan fotogramas: sin él, el seguidor supone que todos llegan
        al mismo ritmo, busca cada vehículo donde ya no está y lo pierde.
        """
        # El modelo puede ver un mismo vehículo como coche y camión a la vez.
        unicos = vehiculos.with_nms(threshold=0.7, class_agnostic=True)
        seguidos = self._seguidor.update(unicos, timestamp=segundo)
        # -1 significa que la librería aún no está segura de que sea un vehículo real.
        seguidos = seguidos[seguidos.tracker_id != -1]
        seguidos.class_id = np.array(
            [
                self._votar(int(identificador), int(clase), float(confianza))
                for identificador, clase, confianza in zip(
                    seguidos.tracker_id, seguidos.class_id, seguidos.confidence, strict=True
                )
            ],
            dtype=int,
        )
        return seguidos

    def _votar(self, identificador: int, clase: int, confianza: float) -> int:
        """Evita que un vehículo cambie de tipo de un fotograma a otro."""
        votos = self._votos[identificador]
        votos[clase] += confianza
        return max(votos, key=votos.get)

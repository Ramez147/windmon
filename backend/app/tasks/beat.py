"""Beat scheduler that touches the heartbeat file on every tick (Docker healthcheck).

tick() runs at least every `beat_max_loop_interval` seconds (5 s).
"""

from typing import Any

from celery.beat import PersistentScheduler

from app.core.config import get_settings


class HeartbeatScheduler(PersistentScheduler):  # type: ignore[misc]
    def tick(self, *args: Any, **kwargs: Any) -> float:
        get_settings().heartbeat_file.touch()
        return float(super().tick(*args, **kwargs))

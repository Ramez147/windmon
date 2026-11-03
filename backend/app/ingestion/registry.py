import logging
import uuid
from collections.abc import Callable, Mapping
from datetime import datetime

from app.schemas.telemetry import TurbineInfo, ValidationContext, ValidationLimits

logger = logging.getLogger(__name__)


class TurbineRegistry:
    """In-memory cache of known turbines for the validator; refreshed periodically.

    A failed refresh keeps the last known state, so a database outage does not
    turn valid messages into "unknown turbine" rejects.
    """

    def __init__(
        self,
        loader: Callable[[], Mapping[uuid.UUID, TurbineInfo]],
        limits: ValidationLimits,
    ) -> None:
        self._loader = loader
        self._limits = limits
        self._turbines: Mapping[uuid.UUID, TurbineInfo] = {}

    def refresh(self) -> None:
        self._turbines = dict(self._loader())
        logger.info("turbine registry refreshed: %d turbines", len(self._turbines))

    def try_refresh(self) -> None:
        try:
            self.refresh()
        except Exception:
            logger.warning("turbine registry refresh failed, keeping last state", exc_info=True)

    def context(self, now: datetime) -> ValidationContext:
        return ValidationContext(turbines=self._turbines, now=now, limits=self._limits)

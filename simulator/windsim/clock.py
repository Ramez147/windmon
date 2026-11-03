"""One simulator time base for backfill and live operation (decisions A1/A2).

The simulator walks event time t from `now - SIM_BACKFILL_DAYS` in steps of
SIM_SAMPLE_INTERVAL_S. While t lies in the past it publishes as fast as allowed
(SIM_TIME_FACTOR, 0 = unlimited) in batches; once t reaches the wall clock it
switches to real time and publishes every step immediately. Both phases use the
same model, the same step function and the same AMQP path.
"""

import asyncio
import json
import logging
import math
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from windsim.malformed import MalformedInjector
from windsim.model import ParkModel

logger = logging.getLogger(__name__)

PROGRESS_LOG_INTERVAL_S = 10.0

Publish = Callable[[list[bytes]], Awaitable[None]]


def backfill_start(now: datetime, days: float, align_s: float) -> datetime:
    """Start of the backfill, floored to the alignment grid (UTC).

    Aligning to the 10-minute bin grid (SIM_BACKFILL_ALIGN_S=600) makes the
    first bin complete; the grid is also a multiple of the sample interval.
    """
    raw = (now - timedelta(days=days)).timestamp()
    return datetime.fromtimestamp(math.floor(raw / align_s) * align_s, UTC)


class Simulation:
    def __init__(
        self,
        *,
        model: ParkModel,
        injector: MalformedInjector,
        publish: Publish,
        backfill_days: float,
        interval_s: float,
        time_factor: float,
        batch_size: int,
        align_s: float | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        on_step: Callable[[], None] = lambda: None,
    ) -> None:
        self._model = model
        self._injector = injector
        self._publish = publish
        self._backfill_days = backfill_days
        self._interval = timedelta(seconds=interval_s)
        self._align_s = align_s if align_s is not None else interval_s
        if self._align_s % interval_s:
            raise ValueError("backfill alignment must be a multiple of the sample interval")
        self._time_factor = time_factor
        self._batch_size = batch_size
        self._now = now
        self._sleep = sleep
        self._monotonic = monotonic
        self._on_step = on_step
        self._buffer: list[bytes] = []
        self._pending_valid = 0
        self._pending_malformed = 0
        self.published_valid = 0
        self.published_malformed = 0
        self.live = False
        self.start: datetime | None = None

    async def _flush(self) -> None:
        if not self._buffer:
            return
        await self._publish(self._buffer)
        self.published_valid += self._pending_valid
        self.published_malformed += self._pending_malformed
        self._buffer, self._pending_valid, self._pending_malformed = [], 0, 0

    def _emit(self, t: datetime) -> None:
        samples = self._model.step(t)
        extras = self._injector.extra_messages(samples)
        self._buffer.extend(_encode(m) for m in samples + extras)
        self._pending_valid += len(samples)
        self._pending_malformed += len(extras)

    async def run(self, max_steps: int | None = None) -> None:
        start = backfill_start(self._now(), self._backfill_days, self._align_s)
        self.start = start
        self._model.begin(start)
        logger.info("simulation starts at %s (backfill %.2f days)", start, self._backfill_days)
        real_start = last_log = self._monotonic()
        t, steps = start, 0

        while max_steps is None or steps < max_steps:
            wall = self._now()
            if t > wall:
                if not self.live:
                    await self._flush()
                    self.live = True
                    logger.info(
                        "backfill done in %.1fs: published valid=%d malformed=%d; now live",
                        self._monotonic() - real_start,
                        self.published_valid,
                        self.published_malformed,
                    )
                await self._sleep((t - wall).total_seconds())
            elif self._time_factor > 0:
                ahead = (t - start).total_seconds() / self._time_factor - (
                    self._monotonic() - real_start
                )
                if ahead > 0:
                    await self._sleep(ahead)

            self._emit(t)
            if self.live or len(self._buffer) >= self._batch_size:
                await self._flush()

            if self._monotonic() - last_log >= PROGRESS_LOG_INTERVAL_S:
                last_log = self._monotonic()
                logger.info(
                    "%s at %s: published valid=%d malformed=%d",
                    "live" if self.live else "backfill",
                    t.isoformat(),
                    self.published_valid,
                    self.published_malformed,
                )
            self._on_step()
            t += self._interval
            steps += 1

        await self._flush()


def _encode(message: dict[str, Any]) -> bytes:
    return json.dumps(message, separators=(",", ":")).encode()

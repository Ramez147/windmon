"""Aggregation job: DB adapter around the pure aggregation (Celery-free, testable).

One run, per turbine:
  watermark/last bin -> pending_range -> fetch raw -> aggregate_bin -> insert bins
Each turbine is committed in its own transaction, so a crash leaves only whole
turbine batches behind; the next run continues after the last stored bin.
Runs never overlap: a session-level Postgres advisory lock is held for the run.
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from sqlalchemy import Engine, text

from app.core.config import Settings
from app.preprocessing.aggregation import BinConfig, aggregate_bin, group_by_bin, pending_range
from app.repositories import telemetry as repo

logger = logging.getLogger(__name__)

# Arbitrary, fixed key for pg advisory locks of the aggregation job
AGGREGATION_LOCK_KEY = 0x57494E44  # "WIND"


@dataclass
class AggregationResult:
    locked: bool = True
    bins_written: dict[uuid.UUID, int] = field(default_factory=dict)
    valid_bins: int = 0
    more_pending: bool = False

    @property
    def total_bins(self) -> int:
        return sum(self.bins_written.values())


@contextmanager
def advisory_lock(engine: Engine, key: int) -> Iterator[bool]:
    """Non-blocking session-level lock; released on exit or when the connection dies."""
    with engine.connect() as connection:
        acquired = bool(
            connection.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}).scalar_one()
        )
        connection.commit()
        try:
            yield acquired
        finally:
            if acquired:
                connection.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
                connection.commit()


def bin_config(settings: Settings) -> BinConfig:
    return BinConfig(
        bin_size_s=settings.bin_size_s,
        expected_sample_interval_s=settings.expected_sample_interval_s,
        min_samples_per_bin_pct=settings.min_samples_per_bin_pct,
    )


def aggregate_closed_bins(engine: Engine, settings: Settings) -> AggregationResult:
    with advisory_lock(engine, AGGREGATION_LOCK_KEY) as acquired:
        if not acquired:
            return AggregationResult(locked=False)
        return _run(engine, settings)


def _run(engine: Engine, settings: Settings) -> AggregationResult:
    config = bin_config(settings)
    result = AggregationResult()
    with engine.connect() as connection:
        limits_by_turbine = repo.turbine_limits(connection)

    for turbine_id, limits in limits_by_turbine.items():
        with engine.begin() as connection:
            first_raw, watermark = repo.raw_bounds(connection, turbine_id)
            window = pending_range(
                repo.last_bin_start(connection, turbine_id),
                first_raw,
                watermark,
                settings.bin_size_s,
                settings.aggregation_grace_s,
                settings.aggregation_max_bins_per_run,
            )
            if window is None:
                continue
            start, end, more = window
            samples = repo.fetch_raw(connection, turbine_id, start, end)
            bins = [
                b
                for bin_ts, group in group_by_bin(samples, settings.bin_size_s).items()
                if (b := aggregate_bin(bin_ts, group, limits, config)) is not None
            ]
            written = repo.insert_bins(connection, turbine_id, bins)

        result.bins_written[turbine_id] = written
        result.valid_bins += sum(1 for b in bins if b.is_valid)
        result.more_pending |= more
        logger.info(
            "turbine %s: %d bins aggregated [%s, %s)%s",
            turbine_id,
            written,
            start.isoformat(),
            end.isoformat(),
            ", more pending" if more else "",
        )
    return result

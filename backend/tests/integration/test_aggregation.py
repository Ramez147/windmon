"""Aggregation job against PostgreSQL: storm bin, idempotency, watermark, lock, C2."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, delete, select

from app.core.config import Settings
from app.models import RawTelemetry, TelemetryData
from app.repositories.raw_telemetry import insert_raw_telemetry
from app.repositories.telemetry import count_samples_in_aggregated_bins, delete_raw_before
from app.seed.loader import SeedResult
from app.tasks.aggregation import AGGREGATION_LOCK_KEY, advisory_lock, aggregate_closed_bins

pytestmark = pytest.mark.integration

T3 = uuid.UUID("00000000-0000-4000-8000-000000000003")
# Far future so the rows of this module never collide with other test modules
BIN = datetime(2031, 5, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def clean_t3(engine: Engine, first_seed: SeedResult) -> Iterator[None]:
    """T3 is reserved for this module; start and end without T3 data."""

    def wipe() -> None:
        with engine.begin() as connection:
            connection.execute(delete(TelemetryData).where(TelemetryData.turbine_id == T3))
            connection.execute(delete(RawTelemetry).where(RawTelemetry.turbine_id == T3))

    wipe()
    yield
    wipe()


def samples(start: datetime, n: int = 60, **overrides: Any) -> list[dict[str, Any]]:
    rows = []
    for i in range(n):
        row: dict[str, Any] = {
            "turbine_id": T3,
            "timestamp": start + timedelta(seconds=10 * i),
            "wind_speed_ms": 8.0,
            "active_power_kw": 900.0,
            "pitch_angle_deg": 0.0,
            "generator_temp_c": 60.0,
            "yaw_error_deg": 0.0,
            "status_flag": "OPERATING",
        }
        row.update(overrides)
        rows.append(row)
    return rows


def insert(engine: Engine, rows: list[dict[str, Any]]) -> list[uuid.UUID]:
    with engine.begin() as connection:
        return insert_raw_telemetry(connection, rows)


def bins(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        return list(
            connection.execute(
                select(TelemetryData)
                .where(TelemetryData.turbine_id == T3)
                .order_by(TelemetryData.timestamp)
            ).all()
        )


def watermark_after(bin_start: datetime, settings: Settings) -> list[dict[str, Any]]:
    """One sample far enough after the bin to close it (end + grace)."""
    ts = bin_start + timedelta(seconds=settings.bin_size_s + settings.aggregation_grace_s)
    return samples(ts, n=1)


def test_storm_bin_is_stored_invalid_and_second_run_adds_nothing(
    engine: Engine, db_settings: Settings, clean_t3: None
) -> None:
    insert(engine, samples(BIN, wind_speed_ms=27.0, active_power_kw=0.0))
    insert(engine, watermark_after(BIN, db_settings))

    first = aggregate_closed_bins(engine, db_settings)
    second = aggregate_closed_bins(engine, db_settings)

    [stored] = bins(engine)
    assert stored.timestamp == BIN
    assert stored.is_valid is False
    assert stored.filter_reason == "storm"
    assert stored.sample_count == 60
    assert stored.active_power_kw == 0.0
    assert stored.deviation_pct is None
    assert first.bins_written[T3] == 1
    assert second.bins_written.get(T3, 0) == 0


def test_valid_bins_on_grid_and_open_bin_waits_for_watermark(
    engine: Engine, db_settings: Settings, clean_t3: None
) -> None:
    # 2 full bins; watermark 12:20:40 closes 12:10 (needs 12:20:30), not yet 12:20
    insert(engine, samples(BIN, n=120))
    insert(engine, samples(BIN + timedelta(minutes=20, seconds=30), n=2))

    aggregate_closed_bins(engine, db_settings)

    stored = bins(engine)
    assert [b.timestamp for b in stored] == [BIN, BIN + timedelta(minutes=10)]
    assert all(b.is_valid and b.sample_count == 60 for b in stored)
    assert stored[0].wind_speed_ms == pytest.approx(8.0)


def test_grace_period_delays_closing(engine: Engine, db_settings: Settings, clean_t3: None) -> None:
    insert(engine, samples(BIN))
    almost = BIN + timedelta(seconds=db_settings.bin_size_s + db_settings.aggregation_grace_s - 10)
    insert(engine, samples(almost, n=1))

    aggregate_closed_bins(engine, db_settings)
    assert bins(engine) == []

    insert(engine, watermark_after(BIN, db_settings))
    aggregate_closed_bins(engine, db_settings)
    assert len(bins(engine)) == 1


def test_batches_continue_and_report_more_pending(
    engine: Engine, db_settings: Settings, clean_t3: None
) -> None:
    settings = db_settings.model_copy(update={"aggregation_max_bins_per_run": 2})
    insert(engine, samples(BIN, n=5 * 60))  # five full bins + watermark from the last
    insert(engine, watermark_after(BIN + timedelta(minutes=40), settings))

    runs = []
    while True:
        result = aggregate_closed_bins(engine, settings)
        runs.append(result.bins_written.get(T3, 0))
        if not result.more_pending:
            break

    assert runs == [2, 2, 1]
    timestamps = [b.timestamp for b in bins(engine)]
    assert timestamps == [BIN + timedelta(minutes=10 * i) for i in range(5)]


def test_runs_do_not_overlap(engine: Engine, db_settings: Settings, clean_t3: None) -> None:
    insert(engine, samples(BIN))
    insert(engine, watermark_after(BIN, db_settings))

    with advisory_lock(engine, AGGREGATION_LOCK_KEY) as held:
        assert held
        blocked = aggregate_closed_bins(engine, db_settings)

    assert blocked.locked is False
    assert bins(engine) == []
    assert aggregate_closed_bins(engine, db_settings).bins_written[T3] == 1


def test_late_sample_is_stored_counted_but_not_reaggregated(
    engine: Engine, db_settings: Settings, clean_t3: None
) -> None:
    insert(engine, samples(BIN, n=59))  # 12:00:00 .. 12:09:40
    insert(engine, watermark_after(BIN, db_settings))
    aggregate_closed_bins(engine, db_settings)

    late_ids = insert(engine, samples(BIN + timedelta(seconds=590), n=1))  # 12:09:50
    aggregate_closed_bins(engine, db_settings)

    with engine.connect() as connection:
        late = count_samples_in_aggregated_bins(connection, late_ids, db_settings.bin_size_s)
    [stored] = bins(engine)
    assert len(late_ids) == 1
    assert late == 1
    assert stored.sample_count == 59


def test_retention_deletes_only_old_raw_samples(
    engine: Engine, db_settings: Settings, clean_t3: None
) -> None:
    insert(engine, samples(BIN, n=3))
    insert(engine, samples(BIN + timedelta(days=20), n=2))

    with engine.begin() as connection:
        deleted = delete_raw_before(connection, BIN + timedelta(days=14))

    with engine.connect() as connection:
        remaining = connection.execute(
            select(RawTelemetry.timestamp).where(RawTelemetry.turbine_id == T3)
        ).all()
    assert deleted == 3
    assert len(remaining) == 2

"""Power curve analysis job against PostgreSQL (SPEC §5.2): lifecycle, idempotency, restarts."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, delete, insert, select

from app.core.config import Settings
from app.models import DiagnosticLog, TelemetryData, UnderperformanceEvent
from app.repositories import analysis as analysis_repo
from app.seed.loader import SeedResult
from app.tasks.analysis import analyze_turbine

pytestmark = pytest.mark.integration

T4 = uuid.UUID("00000000-0000-4000-8000-000000000004")
BIN0 = datetime(2032, 3, 1, 0, 0, tzinfo=UTC)
STEP = timedelta(minutes=10)
WIND = 8.0
P_SOLL = 910.0  # reference curve at 8 m/s


@pytest.fixture
def clean_t4(engine: Engine, first_seed: SeedResult) -> Iterator[None]:
    """T4 is reserved for this module."""

    def wipe() -> None:
        with engine.begin() as connection:
            connection.execute(
                delete(UnderperformanceEvent).where(UnderperformanceEvent.turbine_id == T4)
            )
            connection.execute(delete(TelemetryData).where(TelemetryData.turbine_id == T4))

    wipe()
    yield
    wipe()


def add_bins(engine: Engine, deviations: list[float | None], start_index: int = 0) -> None:
    """Valid bins at 8 m/s with the given shortfall; None = storm-filtered bin."""
    rows: list[dict[str, Any]] = []
    for offset, dev in enumerate(deviations):
        valid = dev is not None
        rows.append(
            {
                "turbine_id": T4,
                "timestamp": BIN0 + (start_index + offset) * STEP,
                "wind_speed_ms": WIND if valid else 27.0,
                "active_power_kw": P_SOLL * (1 - dev / 100) if dev is not None else 0.0,
                "pitch_angle_deg": 0.0,
                "generator_temp_c": 60.0,
                "yaw_error_deg": 0.0,
                "status_flag": "OPERATING" if valid else "STOPPED",
                "sample_count": 60,
                "is_valid": valid,
                "filter_reason": None if valid else "storm",
            }
        )
    with engine.begin() as connection:
        connection.execute(insert(TelemetryData), rows)


def events(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        return list(
            connection.execute(
                select(UnderperformanceEvent)
                .where(UnderperformanceEvent.turbine_id == T4)
                .order_by(UnderperformanceEvent.start_time)
            ).all()
        )


def bins(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        return list(
            connection.execute(
                select(
                    TelemetryData.timestamp, TelemetryData.deviation_pct, TelemetryData.analyzed_at
                )
                .where(TelemetryData.turbine_id == T4)
                .order_by(TelemetryData.timestamp)
            ).all()
        )


def snapshot(engine: Engine) -> tuple[list[Any], list[Any]]:
    """Comparable result without generated ids and processing timestamps."""
    evs = [
        (e.start_time, e.end_time, round(e.deviation_pct, 9), e.severity, e.status, e.reopen_count)
        for e in events(engine)
    ]
    devs = [
        (b.timestamp, None if b.deviation_pct is None else round(b.deviation_pct, 9))
        for b in bins(engine)
    ]
    return evs, devs


def analyze_all(engine: Engine, settings: Settings) -> int:
    runs = 0
    while True:
        runs += 1
        if not analyze_turbine(engine, settings, T4).more_pending:
            return runs


def test_constant_twenty_percent_shortfall_opens_continues_and_closes_one_event(
    engine: Engine, db_settings: Settings, clean_t4: None
) -> None:
    add_bins(engine, [0, 0, 0, 20, 20, 20])

    first = analyze_turbine(engine, db_settings, T4)

    [event] = events(engine)
    assert first.opened == 1
    assert event.status == "open"
    assert event.start_time == BIN0 + 3 * STEP
    assert event.end_time is None
    assert event.deviation_pct == pytest.approx(20.0)
    assert event.severity == "medium"
    assert first.events_to_diagnose == [event.id]

    add_bins(engine, [20, 0, 0, 0], start_index=6)
    second = analyze_turbine(engine, db_settings, T4)

    [event] = events(engine)  # still exactly one event: continued, then closed
    assert second.opened == 0 and second.closed == 1
    assert event.status == "closed"
    # window means: (20,0)=10 -> not < 10, stays open; (0,0)=0 -> close
    assert event.end_time == BIN0 + 9 * STEP
    assert event.deviation_pct == pytest.approx(20.0)
    assert event.severity == "medium"


def test_deviation_filled_only_for_valid_assessable_bins(
    engine: Engine, db_settings: Settings, clean_t4: None
) -> None:
    add_bins(engine, [5.0, None, 7.5])
    with engine.begin() as connection:  # one valid bin with P_soll < 5 % rated (3.5 m/s)
        connection.execute(
            insert(TelemetryData).values(
                turbine_id=T4,
                timestamp=BIN0 + 3 * STEP,
                wind_speed_ms=3.5,
                active_power_kw=60.0,
                pitch_angle_deg=0.0,
                generator_temp_c=40.0,
                yaw_error_deg=0.0,
                status_flag="OPERATING",
                sample_count=60,
                is_valid=True,
                filter_reason=None,
            )
        )

    analyze_turbine(engine, db_settings, T4)

    stored = bins(engine)
    assert [b.deviation_pct for b in stored][1:] == [None, pytest.approx(7.5), None]
    assert stored[0].deviation_pct == pytest.approx(5.0)
    assert all(b.analyzed_at is not None for b in stored)


def test_second_run_changes_nothing(engine: Engine, db_settings: Settings, clean_t4: None) -> None:
    add_bins(engine, [0, 25, 25, 25, 0, 0, 30, 30])
    analyze_turbine(engine, db_settings, T4)
    before = snapshot(engine), [b.analyzed_at for b in bins(engine)]

    again = analyze_turbine(engine, db_settings, T4)

    assert again.bins == 0
    assert (snapshot(engine), [b.analyzed_at for b in bins(engine)]) == before


def test_small_runs_give_the_same_result_as_one_run(
    engine: Engine, db_settings: Settings, clean_t4: None
) -> None:
    series: list[float | None] = [
        0,
        13,
        14,
        None,
        25,
        9,
        8,
        None,
        None,
        30,
        30,
        5,
        2,
        13,
        None,
        40,
        40,
    ]
    add_bins(engine, series)
    analyze_all(engine, db_settings)
    one_run = snapshot(engine)

    with engine.begin() as connection:
        connection.execute(
            delete(UnderperformanceEvent).where(UnderperformanceEvent.turbine_id == T4)
        )
        connection.execute(delete(TelemetryData).where(TelemetryData.turbine_id == T4))
    add_bins(engine, series)
    small = db_settings.model_copy(update={"analysis_max_bins_per_run": 3})
    runs = analyze_all(engine, small)

    assert runs == 6
    assert snapshot(engine) == one_run
    # all disturbances lie within 24 h of each other: one event, reopened twice
    [event] = one_run[0]
    assert event[-1] == 2


def test_crash_mid_run_rolls_back_everything(
    engine: Engine, db_settings: Settings, clean_t4: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_bins(engine, [0, 20, 20, 20])

    def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("worker killed")

    monkeypatch.setattr(analysis_repo, "mark_bins", boom)
    with pytest.raises(RuntimeError):
        analyze_turbine(engine, db_settings, T4)

    assert events(engine) == []  # the event insert was rolled back too
    assert all(b.analyzed_at is None for b in bins(engine))

    monkeypatch.undo()
    analyze_turbine(engine, db_settings, T4)
    assert len(events(engine)) == 1
    assert all(b.analyzed_at is not None for b in bins(engine))


def test_open_event_without_assessable_bins_closes_after_24h_event_time(
    engine: Engine, db_settings: Settings, clean_t4: None
) -> None:
    add_bins(engine, [20, 20] + [None] * 143)  # last valid bin ends at BIN0+2 bins
    analyze_turbine(engine, db_settings, T4)
    assert events(engine)[0].status == "open"

    add_bins(engine, [None], start_index=145)  # 24 h after the last assessable bin
    analyze_turbine(engine, db_settings, T4)

    [event] = events(engine)
    assert event.status == "closed"
    assert event.end_time == BIN0 + 2 * STEP


def test_diagnostics_are_not_touched(engine: Engine, db_settings: Settings, clean_t4: None) -> None:
    add_bins(engine, [20, 20])
    analyze_turbine(engine, db_settings, T4)
    with engine.connect() as connection:
        count = connection.execute(select(DiagnosticLog.id)).all()

    assert count == []


def test_flutter_within_merge_gap_reopens_the_stored_event(
    engine: Engine, db_settings: Settings, clean_t4: None
) -> None:
    add_bins(engine, [20, 20, 0, 0])
    analyze_turbine(engine, db_settings, T4)
    add_bins(engine, [20, 20], start_index=4)

    result = analyze_turbine(engine, db_settings, T4)

    [event] = events(engine)
    assert result.reopened == 1 and result.opened == 0
    assert event.status == "open" and event.end_time is None
    assert event.reopen_count == 1
    assert event.start_time == BIN0
    assert result.events_to_diagnose == [event.id]


def test_stale_closed_event_is_not_reopened_in_the_database(
    engine: Engine, db_settings: Settings, clean_t4: None
) -> None:
    stale: list[float | None] = [20.0, 20.0, *([None] * 144)]  # stale close after 24 h
    add_bins(engine, stale)
    analyze_turbine(engine, db_settings, T4)
    add_bins(engine, [20, 20], start_index=146)

    analyze_turbine(engine, db_settings, T4)

    first, second = events(engine)
    assert first.status == "closed" and first.closed_stale is True
    assert first.reopen_count == 0
    assert second.status == "open"

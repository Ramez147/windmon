import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import (
    Connection,
    Engine,
    create_engine,
    delete,
    func,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import DeclarativeBase

from app.core.config import Settings
from app.migrate import alembic_config
from app.models import (
    Base,
    DiagnosticLog,
    PowerCurvePoint,
    RawTelemetry,
    TelemetryData,
    Turbine,
    UnderperformanceEvent,
)
from app.seed.loader import SeedResult, seed_database
from tests.integration.conftest import temporary_database

pytestmark = pytest.mark.integration

T1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
UNKNOWN = uuid.UUID("00000000-0000-4000-8000-0000000000ff")
TS = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
CURVE_POINTS_PER_TURBINE = 13


def sample(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "turbine_id": T1,
        "timestamp": TS,
        "wind_speed_ms": 8.0,
        "active_power_kw": 900.0,
        "pitch_angle_deg": 0.0,
        "generator_temp_c": 60.0,
        "yaw_error_deg": 1.0,
        "status_flag": "OPERATING",
    }
    row.update(overrides)
    return row


def bin_row(**overrides: Any) -> dict[str, Any]:
    row = sample(sample_count=60, is_valid=True, filter_reason=None, deviation_pct=1.0)
    row.update(overrides)
    return row


def event_row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "turbine_id": T1,
        "start_time": TS,
        "end_time": None,
        "deviation_pct": 15.0,
        "severity": "low",
        "status": "open",
    }
    row.update(overrides)
    return row


def insert_row(conn: Connection, model: type[DeclarativeBase], values: dict[str, Any]) -> Any:
    return conn.execute(insert(model).values(values).returning(model.id)).scalar_one()  # type: ignore[attr-defined]


def assert_rejected(conn: Connection, model: type[DeclarativeBase], values: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError), conn.begin_nested():
        insert_row(conn, model, values)


def count(conn: Connection, model: type[DeclarativeBase]) -> int:
    return conn.execute(select(func.count()).select_from(model)).scalar_one()


# --- migration -------------------------------------------------------------


def test_models_match_migration(engine: Engine) -> None:
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert diff == []


def test_all_timestamp_columns_are_timestamptz(conn: Connection) -> None:
    rows = conn.execute(
        text(
            "SELECT table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'public' AND data_type LIKE 'timestamp%'"
        )
    ).all()

    # raw_telemetry: timestamp, received_at · telemetry_data: timestamp, analyzed_at
    # underperformance_event: start_time, end_time · diagnostic_log: created_at
    assert len(rows) == 7
    assert {row.data_type for row in rows} == {"timestamp with time zone"}


def test_downgrade_to_base_and_upgrade_again(settings: Settings) -> None:
    with temporary_database(settings) as db:
        url = db.database_url
        config = alembic_config(url)
        command.upgrade(config, "head")
        command.downgrade(config, "base")
        command.upgrade(config, "head")

        engine = create_engine(url)
        with engine.connect() as connection:
            tables = connection.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            ).scalars()
            assert set(tables) >= {"turbine", "telemetry_data", "diagnostic_log"}
        engine.dispose()


# --- seed ------------------------------------------------------------------


def test_first_seed_inserts_four_turbines_with_curves(
    conn: Connection, first_seed: SeedResult
) -> None:
    assert first_seed == SeedResult(
        turbines_inserted=4, curve_points_inserted=4 * CURVE_POINTS_PER_TURBINE
    )
    # API tests (M9) may add turbines to the shared session database
    names = conn.execute(select(Turbine.name).order_by(Turbine.name)).scalars().all()
    assert [n for n in names if n.startswith("T")] == ["T1", "T2", "T3", "T4"]


def test_second_seed_run_changes_nothing(conn: Connection, settings: Settings) -> None:
    def snapshot() -> tuple[list[Any], list[Any]]:
        turbines = conn.execute(select(Turbine.__table__).order_by(Turbine.id)).all()
        points = conn.execute(select(PowerCurvePoint.__table__).order_by(PowerCurvePoint.id)).all()
        return list(turbines), list(points)

    before = snapshot()

    result = seed_database(conn, settings.seed_dir)

    assert result == SeedResult(turbines_inserted=0, curve_points_inserted=0)
    assert snapshot() == before


T1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
T2 = uuid.UUID("00000000-0000-4000-8000-000000000002")


def test_seed_fills_missing_coordinates_but_keeps_existing(
    conn: Connection, settings: Settings
) -> None:
    conn.execute(update(Turbine).where(Turbine.id == T1).values(latitude=None, longitude=None))
    conn.execute(update(Turbine).where(Turbine.id == T2).values(latitude=1.0, longitude=2.0))

    seed_database(conn, settings.seed_dir)

    coords = dict(
        (row.id, (row.latitude, row.longitude))
        for row in conn.execute(select(Turbine.id, Turbine.latitude, Turbine.longitude))
    )
    assert None not in coords[T1]
    assert coords[T2] == (1.0, 2.0)


@pytest.mark.parametrize(
    "values",
    [{"latitude": 54.0, "longitude": None}, {"latitude": 91.0, "longitude": 8.0}],
)
def test_turbine_coordinates_are_checked(conn: Connection, values: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError), conn.begin_nested():
        conn.execute(update(Turbine).where(Turbine.id == T1).values(**values))


# --- unique constraints ----------------------------------------------------


def test_raw_telemetry_is_unique_per_turbine_and_timestamp(conn: Connection) -> None:
    insert_row(conn, RawTelemetry, sample())

    assert_rejected(conn, RawTelemetry, sample(wind_speed_ms=9.0))


def test_raw_telemetry_on_conflict_do_nothing_is_idempotent(conn: Connection) -> None:
    # Other test modules (ingestion) leave committed rows in the session DB: compare deltas
    before = count(conn, RawTelemetry)
    stmt = (
        pg_insert(RawTelemetry).values(sample()).on_conflict_do_nothing().returning(RawTelemetry.id)
    )

    assert len(conn.execute(stmt).all()) == 1
    assert len(conn.execute(stmt).all()) == 0
    assert count(conn, RawTelemetry) == before + 1


def test_raw_telemetry_same_timestamp_other_turbine_is_allowed(conn: Connection) -> None:
    before = count(conn, RawTelemetry)
    insert_row(conn, RawTelemetry, sample())
    insert_row(conn, RawTelemetry, sample(turbine_id=uuid.UUID(int=T1.int + 1)))

    assert count(conn, RawTelemetry) == before + 2


def test_telemetry_data_is_unique_per_turbine_and_timestamp(conn: Connection) -> None:
    insert_row(conn, TelemetryData, bin_row())

    assert_rejected(conn, TelemetryData, bin_row())


def test_power_curve_point_is_unique_per_turbine_and_wind_speed(conn: Connection) -> None:
    assert_rejected(
        conn, PowerCurvePoint, {"turbine_id": T1, "wind_speed_ms": 8.0, "power_kw": 1.0}
    )


def test_turbine_name_is_unique(conn: Connection) -> None:
    assert_rejected(conn, Turbine, {"name": "T1", "location": "x", "rated_power_kw": 2000.0})


def test_only_one_open_event_per_turbine(conn: Connection) -> None:
    insert_row(conn, UnderperformanceEvent, event_row())

    assert_rejected(conn, UnderperformanceEvent, event_row(start_time=TS + timedelta(hours=1)))


def test_closed_events_do_not_block_a_new_open_event(conn: Connection) -> None:
    closed = event_row(status="closed", end_time=TS + timedelta(minutes=30))
    insert_row(conn, UnderperformanceEvent, closed)
    insert_row(conn, UnderperformanceEvent, closed)
    insert_row(conn, UnderperformanceEvent, event_row(start_time=TS + timedelta(hours=1)))

    assert count(conn, UnderperformanceEvent) == 3


# --- foreign keys ----------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "values"),
    [
        (RawTelemetry, sample(turbine_id=UNKNOWN)),
        (TelemetryData, bin_row(turbine_id=UNKNOWN)),
        (UnderperformanceEvent, event_row(turbine_id=UNKNOWN)),
        (PowerCurvePoint, {"turbine_id": UNKNOWN, "wind_speed_ms": 1.0, "power_kw": 0.0}),
    ],
    ids=["raw_telemetry", "telemetry_data", "event", "power_curve_point"],
)
def test_unknown_turbine_is_rejected(
    conn: Connection, model: type[DeclarativeBase], values: dict[str, Any]
) -> None:
    assert_rejected(conn, model, values)


def test_diagnostic_log_requires_existing_event(conn: Connection) -> None:
    assert_rejected(
        conn,
        DiagnosticLog,
        {
            "event_id": UNKNOWN,
            "root_cause": "x",
            "confidence_score": 0.5,
            "indicator_details": "x",
        },
    )


def test_deleting_event_cascades_to_diagnostics(conn: Connection) -> None:
    event_id = insert_row(conn, UnderperformanceEvent, event_row())
    insert_row(
        conn,
        DiagnosticLog,
        {
            "event_id": event_id,
            "root_cause": "x",
            "confidence_score": 0.5,
            "indicator_details": "x",
        },
    )

    conn.execute(delete(UnderperformanceEvent))

    assert count(conn, DiagnosticLog) == 0


# --- check constraints -----------------------------------------------------


@pytest.mark.parametrize(
    ("model", "values"),
    [
        (RawTelemetry, sample(status_flag="RUNNING")),
        (TelemetryData, bin_row(is_valid=True, filter_reason="storm", deviation_pct=None)),
        (TelemetryData, bin_row(is_valid=False, filter_reason=None, deviation_pct=None)),
        (TelemetryData, bin_row(is_valid=False, filter_reason="storm", deviation_pct=5.0)),
        (TelemetryData, bin_row(filter_reason="hail", is_valid=False, deviation_pct=None)),
        (TelemetryData, bin_row(sample_count=-1)),
        (UnderperformanceEvent, event_row(status="open", end_time=TS)),
        (UnderperformanceEvent, event_row(status="closed", end_time=None)),
        (UnderperformanceEvent, event_row(status="closed", end_time=TS - timedelta(1))),
        (UnderperformanceEvent, event_row(severity="critical")),
    ],
    ids=[
        "unknown_status_flag",
        "valid_bin_with_filter_reason",
        "invalid_bin_without_reason",
        "deviation_on_invalid_bin",
        "unknown_filter_reason",
        "negative_sample_count",
        "open_event_with_end_time",
        "closed_event_without_end_time",
        "end_before_start",
        "unknown_severity",
    ],
)
def test_check_constraint_rejects(
    conn: Connection, model: type[DeclarativeBase], values: dict[str, Any]
) -> None:
    # Bypass ORM-side enum validation: the database itself must reject the row.
    # Over-long enum strings already fail on the VARCHAR length (DataError).
    columns = ", ".join(values)
    params = ", ".join(f":{key}" for key in values)
    with pytest.raises((IntegrityError, DataError)), conn.begin_nested():
        conn.execute(
            text(f"INSERT INTO {model.__tablename__} ({columns}) VALUES ({params})"),
            values,
        )


def test_filtered_bin_is_accepted(conn: Connection) -> None:
    before = count(conn, TelemetryData)  # shared session database: assert the delta
    insert_row(
        conn,
        TelemetryData,
        bin_row(is_valid=False, filter_reason="storm", deviation_pct=None, active_power_kw=0.0),
    )

    assert count(conn, TelemetryData) == before + 1


def test_confidence_must_be_between_zero_and_one(conn: Connection) -> None:
    event_id = insert_row(conn, UnderperformanceEvent, event_row())

    assert_rejected(
        conn,
        DiagnosticLog,
        {
            "event_id": event_id,
            "root_cause": "x",
            "confidence_score": 1.5,
            "indicator_details": "x",
        },
    )

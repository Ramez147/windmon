import uuid
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import Connection, delete, func, select, text
from sqlalchemy.dialects.postgresql import insert

from app.models import RawTelemetry, TelemetryData, Turbine
from app.preprocessing.aggregation import AggregatedBin
from app.preprocessing.filters import RawSample, TurbineLimits

_INSERT_BINS = (
    insert(TelemetryData)
    .on_conflict_do_nothing(index_elements=["turbine_id", "timestamp"])
    .returning(TelemetryData.id)
)


def turbine_limits(connection: Connection) -> dict[uuid.UUID, TurbineLimits]:
    rows = connection.execute(
        select(Turbine.id, Turbine.cut_in_speed_ms, Turbine.cut_out_speed_ms)
    ).all()
    return {
        row.id: TurbineLimits(
            cut_in_speed_ms=row.cut_in_speed_ms, cut_out_speed_ms=row.cut_out_speed_ms
        )
        for row in rows
    }


def last_bin_start(connection: Connection, turbine_id: uuid.UUID) -> datetime | None:
    return connection.execute(
        select(func.max(TelemetryData.timestamp)).where(TelemetryData.turbine_id == turbine_id)
    ).scalar_one()


def raw_bounds(
    connection: Connection, turbine_id: uuid.UUID
) -> tuple[datetime | None, datetime | None]:
    """(earliest, latest) raw timestamp of a turbine; latest is the event-time watermark."""
    row = connection.execute(
        select(func.min(RawTelemetry.timestamp), func.max(RawTelemetry.timestamp)).where(
            RawTelemetry.turbine_id == turbine_id
        )
    ).one()
    return row[0], row[1]


def fetch_raw(
    connection: Connection, turbine_id: uuid.UUID, start: datetime, end: datetime
) -> list[RawSample]:
    rows = connection.execute(
        select(
            RawTelemetry.timestamp,
            RawTelemetry.wind_speed_ms,
            RawTelemetry.active_power_kw,
            RawTelemetry.pitch_angle_deg,
            RawTelemetry.generator_temp_c,
            RawTelemetry.yaw_error_deg,
            RawTelemetry.status_flag,
            RawTelemetry.wind_direction_deg,
            RawTelemetry.rotor_speed_rpm,
            RawTelemetry.ambient_temp_c,
            RawTelemetry.main_bearing_temp_c,
            RawTelemetry.gearbox_oil_temp_c,
        )
        .where(
            RawTelemetry.turbine_id == turbine_id,
            RawTelemetry.timestamp >= start,
            RawTelemetry.timestamp < end,
        )
        .order_by(RawTelemetry.timestamp)
    ).all()
    return [RawSample(*row) for row in rows]


def insert_bins(
    connection: Connection, turbine_id: uuid.UUID, bins: Sequence[AggregatedBin]
) -> int:
    """Idempotent on (turbine_id, timestamp); returns bins actually inserted."""
    if not bins:
        return 0
    rows = [{"turbine_id": turbine_id, **asdict(b)} for b in bins]
    return len(connection.execute(_INSERT_BINS, rows).all())


def count_samples_in_aggregated_bins(
    connection: Connection, raw_ids: Sequence[uuid.UUID], bin_size_s: int
) -> int:
    """How many of the given raw rows belong to a bin that is already aggregated (C2)."""
    if not raw_ids:
        return 0
    query = text(
        "SELECT count(*) FROM raw_telemetry r JOIN telemetry_data t "
        "ON t.turbine_id = r.turbine_id "
        "AND t.timestamp = date_bin(make_interval(secs => :size), r.timestamp, "
        "TIMESTAMPTZ '1970-01-01 00:00:00+00') "
        "WHERE r.id = ANY(:ids)"
    )
    return int(connection.execute(query, {"size": bin_size_s, "ids": list(raw_ids)}).scalar_one())


def delete_raw_before(connection: Connection, cutoff: datetime) -> int:
    result = connection.execute(delete(RawTelemetry).where(RawTelemetry.timestamp < cutoff))
    return int(result.rowcount or 0)

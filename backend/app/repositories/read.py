"""Read-only queries for the API (SPEC §6)."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, Row, Select, func, select

from app.core.enums import EventStatus, Severity
from app.models import (
    DiagnosticLog,
    RawTelemetry,
    TelemetryData,
    Turbine,
    UnderperformanceEvent,
)

_EVENT_COLUMNS = (
    UnderperformanceEvent.id,
    UnderperformanceEvent.turbine_id,
    Turbine.name.label("turbine_name"),
    UnderperformanceEvent.start_time,
    UnderperformanceEvent.end_time,
    UnderperformanceEvent.status,
    UnderperformanceEvent.severity,
    UnderperformanceEvent.deviation_pct,
    UnderperformanceEvent.reopen_count,
)


def _newest_sample_received() -> Any:
    """received_at of the turbine's newest sample (event time). Uses the unique index
    (turbine_id, timestamp) instead of scanning all raw rows for max(received_at)."""
    return (
        select(RawTelemetry.received_at)
        .where(RawTelemetry.turbine_id == Turbine.id)
        .order_by(RawTelemetry.timestamp.desc())
        .limit(1)
        .scalar_subquery()
    )


def turbines(connection: Connection) -> Sequence[Row[Any]]:
    latest_sample = (
        select(func.max(RawTelemetry.timestamp))
        .where(RawTelemetry.turbine_id == Turbine.id)
        .scalar_subquery()
    )
    latest_received = _newest_sample_received()
    latest_bin = (
        select(func.max(TelemetryData.timestamp))
        .where(TelemetryData.turbine_id == Turbine.id)
        .scalar_subquery()
    )
    current_deviation = (
        select(TelemetryData.deviation_pct)
        .where(TelemetryData.turbine_id == Turbine.id, TelemetryData.deviation_pct.is_not(None))
        .order_by(TelemetryData.timestamp.desc())
        .limit(1)
        .scalar_subquery()
    )
    return connection.execute(
        select(
            Turbine.id,
            Turbine.name,
            Turbine.location,
            Turbine.rated_power_kw,
            Turbine.latitude,
            Turbine.longitude,
            latest_sample.label("latest_sample_at"),
            latest_received.label("latest_received_at"),
            latest_bin.label("latest_bin_at"),
            current_deviation.label("current_deviation_pct"),
        ).order_by(Turbine.name)
    ).all()


def turbine_exists(connection: Connection, turbine_id: uuid.UUID) -> bool:
    return (
        connection.execute(select(Turbine.id).where(Turbine.id == turbine_id)).first() is not None
    )


def _events_query() -> Select[Any]:
    return select(*_EVENT_COLUMNS).join(Turbine, Turbine.id == UnderperformanceEvent.turbine_id)


def open_events(connection: Connection) -> dict[uuid.UUID, Row[Any]]:
    rows = connection.execute(
        _events_query().where(UnderperformanceEvent.status == EventStatus.OPEN)
    ).all()
    return {row.turbine_id: row for row in rows}


def events(
    connection: Connection,
    *,
    turbine_id: uuid.UUID | None,
    severity: Severity | None,
    status: EventStatus | None,
    limit: int,
    offset: int,
) -> tuple[Sequence[Row[Any]], int]:
    conditions = []
    if turbine_id is not None:
        conditions.append(UnderperformanceEvent.turbine_id == turbine_id)
    if severity is not None:
        conditions.append(UnderperformanceEvent.severity == severity)
    if status is not None:
        conditions.append(UnderperformanceEvent.status == status)
    total = connection.execute(
        select(func.count()).select_from(UnderperformanceEvent).where(*conditions)
    ).scalar_one()
    rows = connection.execute(
        _events_query()
        .where(*conditions)
        .order_by(UnderperformanceEvent.start_time.desc(), UnderperformanceEvent.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return rows, int(total)


def event(connection: Connection, event_id: uuid.UUID) -> Row[Any] | None:
    return connection.execute(
        _events_query().where(UnderperformanceEvent.id == event_id)
    ).one_or_none()


def diagnoses(connection: Connection, event_id: uuid.UUID) -> Sequence[Row[Any]]:
    return connection.execute(
        select(
            DiagnosticLog.root_cause,
            DiagnosticLog.confidence_score,
            DiagnosticLog.indicator_details,
            DiagnosticLog.created_at,
        )
        .where(DiagnosticLog.event_id == event_id)
        .order_by(DiagnosticLog.confidence_score.desc(), DiagnosticLog.root_cause)
    ).all()


def _bin_range(turbine_id: uuid.UUID, start: datetime | None, end: datetime | None) -> list[Any]:
    conditions: list[Any] = [TelemetryData.turbine_id == turbine_id]
    if start is not None:
        conditions.append(TelemetryData.timestamp >= start)
    if end is not None:
        conditions.append(TelemetryData.timestamp < end)
    return conditions


def telemetry(
    connection: Connection,
    turbine_id: uuid.UUID,
    start: datetime | None,
    end: datetime | None,
    limit: int,
    offset: int,
) -> tuple[Sequence[Row[Any]], int]:
    conditions = _bin_range(turbine_id, start, end)
    total = connection.execute(
        select(func.count()).select_from(TelemetryData).where(*conditions)
    ).scalar_one()
    rows = connection.execute(
        select(
            TelemetryData.timestamp,
            TelemetryData.wind_speed_ms,
            TelemetryData.active_power_kw,
            TelemetryData.pitch_angle_deg,
            TelemetryData.generator_temp_c,
            TelemetryData.yaw_error_deg,
            TelemetryData.status_flag,
            TelemetryData.sample_count,
            TelemetryData.is_valid,
            TelemetryData.filter_reason,
            TelemetryData.deviation_pct,
            TelemetryData.wind_direction_deg,
            TelemetryData.rotor_speed_rpm,
            TelemetryData.ambient_temp_c,
            TelemetryData.main_bearing_temp_c,
            TelemetryData.gearbox_oil_temp_c,
        )
        .where(*conditions)
        .order_by(TelemetryData.timestamp)
        .limit(limit)
        .offset(offset)
    ).all()
    return rows, int(total)


def power_curve_bins(
    connection: Connection,
    turbine_id: uuid.UUID,
    start: datetime | None,
    end: datetime | None,
    limit: int,
) -> Sequence[Row[Any]]:
    """Latest `limit + 1` bins of the range (ascending); caller detects truncation."""
    rows = connection.execute(
        select(
            TelemetryData.timestamp,
            TelemetryData.wind_speed_ms,
            TelemetryData.active_power_kw,
            TelemetryData.is_valid,
            TelemetryData.filter_reason,
            TelemetryData.deviation_pct,
        )
        .where(*_bin_range(turbine_id, start, end))
        .order_by(TelemetryData.timestamp.desc())
        .limit(limit + 1)
    ).all()
    return list(reversed(rows))


def pipeline_turbines(connection: Connection) -> Sequence[Row[Any]]:
    return connection.execute(
        select(
            Turbine.id,
            Turbine.name,
            select(func.max(TelemetryData.timestamp))
            .where(TelemetryData.turbine_id == Turbine.id)
            .scalar_subquery()
            .label("latest_bin_at"),
            _newest_sample_received().label("latest_received_at"),
        ).order_by(Turbine.name)
    ).all()


def park_bins(connection: Connection, start: datetime, end: datetime) -> Sequence[Row[Any]]:
    """All turbines' bins in [start, end), for the daily park statistics (M10)."""
    return connection.execute(
        select(
            TelemetryData.turbine_id,
            TelemetryData.timestamp,
            TelemetryData.wind_speed_ms,
            TelemetryData.active_power_kw,
            TelemetryData.status_flag,
            TelemetryData.is_valid,
            TelemetryData.deviation_pct,
        )
        .where(TelemetryData.timestamp >= start, TelemetryData.timestamp < end)
        .order_by(TelemetryData.turbine_id, TelemetryData.timestamp)
    ).all()


def turbine_master(connection: Connection, turbine_id: uuid.UUID) -> Row[Any] | None:
    """Name, rated power and cut-out of one turbine (M11 insights)."""
    return connection.execute(
        select(Turbine.id, Turbine.name, Turbine.rated_power_kw, Turbine.cut_out_speed_ms).where(
            Turbine.id == turbine_id
        )
    ).one_or_none()


def insight_bins(
    connection: Connection, turbine_id: uuid.UUID, start: datetime, end: datetime
) -> Sequence[Row[Any]]:
    """One turbine's bins in [start, end) with everything the cockpit needs (M11)."""
    return connection.execute(
        select(
            TelemetryData.timestamp,
            TelemetryData.wind_speed_ms,
            TelemetryData.active_power_kw,
            TelemetryData.status_flag,
            TelemetryData.is_valid,
            TelemetryData.filter_reason,
            TelemetryData.deviation_pct,
            TelemetryData.rotor_speed_rpm,
            TelemetryData.generator_temp_c,
            TelemetryData.main_bearing_temp_c,
            TelemetryData.gearbox_oil_temp_c,
            TelemetryData.ambient_temp_c,
        )
        .where(*_bin_range(turbine_id, start, end))
        .order_by(TelemetryData.timestamp)
    ).all()


def open_event_root_causes(connection: Connection, turbine_id: uuid.UUID) -> list[str]:
    """Root cause texts with the highest confidence of the turbine's open event (M11)."""
    event = open_events(connection).get(turbine_id)
    if event is None:
        return []
    rows = diagnoses(connection, event.id)
    if not rows:
        return []
    top = rows[0].confidence_score
    return [row.root_cause for row in rows if row.confidence_score == top]

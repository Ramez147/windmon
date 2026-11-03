import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Connection, Row, bindparam, func, insert, select, update

from app.analysis.analyzer import ClosedEvent, OpenEvent, WindowEntry
from app.analysis.power_curve import ReferenceCurve
from app.core.enums import EventStatus
from app.models import PowerCurvePoint, TelemetryData, Turbine, UnderperformanceEvent

_MARK_BINS = (
    update(TelemetryData)
    .where(TelemetryData.id == bindparam("bin_id"))
    .values(deviation_pct=bindparam("deviation"), analyzed_at=bindparam("analyzed"))
)


def reference_curve(connection: Connection, turbine_id: uuid.UUID) -> ReferenceCurve:
    turbine = connection.execute(
        select(Turbine.rated_power_kw, Turbine.cut_in_speed_ms).where(Turbine.id == turbine_id)
    ).one()
    points = connection.execute(
        select(PowerCurvePoint.wind_speed_ms, PowerCurvePoint.power_kw)
        .where(PowerCurvePoint.turbine_id == turbine_id)
        .order_by(PowerCurvePoint.wind_speed_ms)
    ).all()
    return ReferenceCurve(
        wind_speeds=tuple(p.wind_speed_ms for p in points),
        powers=tuple(p.power_kw for p in points),
        rated_power_kw=turbine.rated_power_kw,
        cut_in_speed_ms=turbine.cut_in_speed_ms,
    )


def pending_bins(connection: Connection, turbine_id: uuid.UUID, limit: int) -> Sequence[Row[Any]]:
    """Not yet analysed bins in event-time order."""
    return connection.execute(
        select(
            TelemetryData.id,
            TelemetryData.timestamp,
            TelemetryData.is_valid,
            TelemetryData.wind_speed_ms,
            TelemetryData.active_power_kw,
        )
        .where(TelemetryData.turbine_id == turbine_id, TelemetryData.analyzed_at.is_(None))
        .order_by(TelemetryData.timestamp)
        .limit(limit)
    ).all()


def _assessable_before(turbine_id: uuid.UUID, before: datetime) -> Any:
    return (
        TelemetryData.turbine_id == turbine_id,
        TelemetryData.analyzed_at.is_not(None),
        TelemetryData.deviation_pct.is_not(None),
        TelemetryData.timestamp < before,
    )


def assessable_history(
    connection: Connection, turbine_id: uuid.UUID, before: datetime, count: int
) -> list[WindowEntry]:
    """Latest `count` analysed assessable bins before `before`, ascending."""
    rows = connection.execute(
        select(TelemetryData.timestamp, TelemetryData.deviation_pct)
        .where(*_assessable_before(turbine_id, before))
        .order_by(TelemetryData.timestamp.desc())
        .limit(count)
    ).all()
    return [WindowEntry(r.timestamp, r.deviation_pct) for r in reversed(rows)]


def last_assessable_end(
    connection: Connection, turbine_id: uuid.UUID, before: datetime, bin_size_s: int
) -> datetime | None:
    latest = connection.execute(
        select(func.max(TelemetryData.timestamp)).where(*_assessable_before(turbine_id, before))
    ).scalar_one()
    return latest + timedelta(seconds=bin_size_s) if latest is not None else None


def open_event(connection: Connection, turbine_id: uuid.UUID) -> tuple[uuid.UUID, OpenEvent] | None:
    row = connection.execute(
        select(
            UnderperformanceEvent.id,
            UnderperformanceEvent.start_time,
            UnderperformanceEvent.deviation_pct,
            UnderperformanceEvent.severity,
        ).where(
            UnderperformanceEvent.turbine_id == turbine_id,
            UnderperformanceEvent.status == EventStatus.OPEN,
        )
    ).one_or_none()
    if row is None:
        return None
    return row.id, OpenEvent(row.start_time, row.deviation_pct, row.severity)


def insert_event(connection: Connection, turbine_id: uuid.UUID, event: OpenEvent) -> uuid.UUID:
    return connection.execute(
        insert(UnderperformanceEvent)
        .values(
            turbine_id=turbine_id,
            start_time=event.start_time,
            deviation_pct=event.deviation_pct,
            severity=event.severity,
            status=EventStatus.OPEN,
        )
        .returning(UnderperformanceEvent.id)
    ).scalar_one()


def update_event(connection: Connection, event_id: uuid.UUID, event: OpenEvent) -> None:
    connection.execute(
        update(UnderperformanceEvent)
        .where(UnderperformanceEvent.id == event_id)
        .values(deviation_pct=event.deviation_pct, severity=event.severity)
    )


def close_event(
    connection: Connection, event_id: uuid.UUID, end_time: datetime, stale: bool
) -> None:
    connection.execute(
        update(UnderperformanceEvent)
        .where(UnderperformanceEvent.id == event_id)
        .values(status=EventStatus.CLOSED, end_time=end_time, closed_stale=stale)
    )


def last_closed_event(
    connection: Connection, turbine_id: uuid.UUID
) -> tuple[uuid.UUID, ClosedEvent] | None:
    row = connection.execute(
        select(
            UnderperformanceEvent.id,
            UnderperformanceEvent.start_time,
            UnderperformanceEvent.end_time,
            UnderperformanceEvent.deviation_pct,
            UnderperformanceEvent.severity,
            UnderperformanceEvent.closed_stale,
        )
        .where(
            UnderperformanceEvent.turbine_id == turbine_id,
            UnderperformanceEvent.status == EventStatus.CLOSED,
        )
        .order_by(UnderperformanceEvent.end_time.desc())
        .limit(1)
    ).one_or_none()
    if row is None:
        return None
    event = OpenEvent(row.start_time, row.deviation_pct, row.severity)
    return row.id, ClosedEvent(event, row.end_time, row.closed_stale)


def reopen_event(connection: Connection, event_id: uuid.UUID, event: OpenEvent) -> None:
    connection.execute(
        update(UnderperformanceEvent)
        .where(UnderperformanceEvent.id == event_id)
        .values(
            status=EventStatus.OPEN,
            end_time=None,
            closed_stale=False,
            deviation_pct=event.deviation_pct,
            severity=event.severity,
            reopen_count=UnderperformanceEvent.reopen_count + 1,
        )
    )


def mark_bins(connection: Connection, updates: Sequence[dict[str, Any]]) -> None:
    """updates: dicts with bin_id, deviation, analyzed."""
    if updates:
        connection.execute(_MARK_BINS, list(updates))

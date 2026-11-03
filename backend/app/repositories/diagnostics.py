import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, Row, delete, func, insert, select

from app.diagnostics.engine import Finding
from app.diagnostics.rules import DiagnosisBin, TrendPoint
from app.models import DiagnosticLog, TelemetryData, UnderperformanceEvent


def event(connection: Connection, event_id: uuid.UUID) -> Row[Any] | None:
    return connection.execute(
        select(
            UnderperformanceEvent.turbine_id,
            UnderperformanceEvent.start_time,
            UnderperformanceEvent.end_time,
        ).where(UnderperformanceEvent.id == event_id)
    ).one_or_none()


def event_window(
    connection: Connection,
    turbine_id: uuid.UUID,
    start: datetime,
    end: datetime | None,
    size: int,
) -> list[DiagnosisBin]:
    """Latest `size` valid, analysed bins of the event period, ascending."""
    query = select(
        TelemetryData.timestamp,
        TelemetryData.wind_speed_ms,
        TelemetryData.deviation_pct,
        TelemetryData.pitch_angle_deg,
        TelemetryData.generator_temp_c,
        TelemetryData.yaw_error_deg,
    ).where(
        TelemetryData.turbine_id == turbine_id,
        TelemetryData.is_valid,
        TelemetryData.analyzed_at.is_not(None),
        TelemetryData.timestamp >= start,
    )
    if end is not None:
        query = query.where(TelemetryData.timestamp < end)
    rows = connection.execute(query.order_by(TelemetryData.timestamp.desc()).limit(size)).all()
    return [DiagnosisBin(*row) for row in reversed(rows)]


def trend_history(
    connection: Connection, turbine_id: uuid.UUID, start: datetime, end: datetime
) -> list[TrendPoint]:
    rows = connection.execute(
        select(TelemetryData.timestamp, TelemetryData.deviation_pct)
        .where(
            TelemetryData.turbine_id == turbine_id,
            TelemetryData.deviation_pct.is_not(None),
            TelemetryData.timestamp >= start,
            TelemetryData.timestamp < end,
        )
        .order_by(TelemetryData.timestamp)
    ).all()
    return [TrendPoint(r.timestamp, r.deviation_pct) for r in rows]


def first_bin(connection: Connection, turbine_id: uuid.UUID) -> datetime | None:
    return connection.execute(
        select(func.min(TelemetryData.timestamp)).where(TelemetryData.turbine_id == turbine_id)
    ).scalar_one()


def current(connection: Connection, event_id: uuid.UUID) -> list[tuple[str, float, str]]:
    rows = connection.execute(
        select(
            DiagnosticLog.root_cause,
            DiagnosticLog.confidence_score,
            DiagnosticLog.indicator_details,
        )
        .where(DiagnosticLog.event_id == event_id)
        .order_by(DiagnosticLog.confidence_score.desc(), DiagnosticLog.root_cause)
    ).all()
    return [(r[0], r[1], r[2]) for r in rows]


def replace(connection: Connection, event_id: uuid.UUID, findings: Sequence[Finding]) -> None:
    connection.execute(delete(DiagnosticLog).where(DiagnosticLog.event_id == event_id))
    connection.execute(
        insert(DiagnosticLog),
        [
            {
                "event_id": event_id,
                "root_cause": f.root_cause,
                "confidence_score": f.confidence,
                "indicator_details": f.details,
            }
            for f in findings
        ],
    )

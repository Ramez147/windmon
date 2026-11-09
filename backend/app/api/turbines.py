import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AwareDatetime
from sqlalchemy import Connection

from app.api.deps import check_limit, get_connection, get_state
from app.api.status import backfill_running, traffic_light
from app.repositories import analysis as analysis_repo
from app.repositories import read
from app.repositories import turbines as turbines_repo
from app.schemas.api import (
    CurvePoint,
    EventSummary,
    Page,
    PowerCurve,
    PowerCurvePoint,
    TelemetryBin,
    TurbineList,
    TurbineOverview,
)
from app.schemas.turbines import TurbineCreate, TurbineDetail, TurbinePosition

if TYPE_CHECKING:
    from app.api.main import AppState

logger = logging.getLogger(__name__)

router = APIRouter(tags=["turbines"])

Conn = Annotated[Connection, Depends(get_connection)]
State = Annotated["AppState", Depends(get_state)]
From = Annotated[AwareDatetime | None, Query(alias="from", description="Inklusive, ISO-8601")]
To = Annotated[AwareDatetime | None, Query(alias="to", description="Exklusive, ISO-8601")]


def _require_turbine(connection: Connection, turbine_id: uuid.UUID) -> None:
    if not read.turbine_exists(connection, turbine_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"turbine {turbine_id} not found")


@router.get("/turbines", response_model=TurbineList)
def list_turbines(connection: Conn, state: State) -> TurbineList:
    settings = state.settings
    now = datetime.now(UTC)
    open_events = read.open_events(connection)
    items, running = [], False
    for row in read.turbines(connection):
        event = open_events.get(row.id)
        items.append(
            TurbineOverview(
                id=row.id,
                name=row.name,
                location=row.location,
                rated_power_kw=row.rated_power_kw,
                latitude=row.latitude,
                longitude=row.longitude,
                traffic_light=traffic_light(
                    row.latest_sample_at,
                    event.severity if event else None,
                    now,
                    timedelta(minutes=settings.status_stale_min),
                ),
                latest_sample_at=row.latest_sample_at,
                latest_received_at=row.latest_received_at,
                latest_bin_at=row.latest_bin_at,
                current_deviation_pct=row.current_deviation_pct,
                open_event=EventSummary.model_validate(event, from_attributes=True)
                if event
                else None,
            )
        )
        running |= backfill_running(
            row.latest_sample_at,
            row.latest_received_at,
            now,
            timedelta(seconds=settings.backfill_lag_s),
            timedelta(seconds=settings.backfill_recent_s),
        )
    return TurbineList(items=items, backfill_running=running)


@router.post(
    "/turbines",
    response_model=TurbineDetail,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"description": "Name schon vergeben"},
        422: {"description": "Ungültige Stammdaten oder Kennlinie"},
    },
)
def create_turbine(body: TurbineCreate, state: State) -> TurbineDetail:
    """Turbine mit Soll-Kennlinie anlegen (M9). Gleiche Regeln wie der Seed."""
    try:
        with state.engine.begin() as connection:
            turbine_id = turbines_repo.create_turbine(connection, body)
    except turbines_repo.DuplicateTurbineNameError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Eine Turbine mit dem Namen „{exc}“ gibt es schon."
        ) from exc
    logger.info("turbine %s created via API: %s", turbine_id, body.name)
    return TurbineDetail(id=turbine_id, **body.model_dump())


@router.get("/turbines/{turbine_id}", response_model=TurbineDetail)
def turbine_detail(turbine_id: uuid.UUID, connection: Conn) -> TurbineDetail:
    detail = turbines_repo.turbine_detail(connection, turbine_id)
    if detail is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"turbine {turbine_id} not found")
    return detail


@router.put(
    "/turbines/{turbine_id}/position",
    response_model=TurbineDetail,
    responses={
        404: {"description": "Turbine unbekannt"},
        422: {"description": "Ungültige Position"},
    },
)
def set_turbine_position(
    turbine_id: uuid.UUID, body: TurbinePosition, state: State
) -> TurbineDetail:
    """Kartenposition setzen oder entfernen (M12). Beide Werte oder beide null."""
    with state.engine.begin() as connection:
        if not turbines_repo.set_position(connection, turbine_id, body):
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"turbine {turbine_id} not found")
        detail = turbines_repo.turbine_detail(connection, turbine_id)
    assert detail is not None
    logger.info("turbine %s position set to %s, %s", turbine_id, body.latitude, body.longitude)
    return detail


@router.get("/turbines/{turbine_id}/telemetry", response_model=Page[TelemetryBin])
def turbine_telemetry(
    turbine_id: uuid.UUID,
    connection: Conn,
    state: State,
    start: From = None,
    end: To = None,
    limit: Annotated[int, Query(ge=1)] = 1000,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[TelemetryBin]:
    _require_turbine(connection, turbine_id)
    check_limit(limit, state)
    rows, total = read.telemetry(connection, turbine_id, start, end, limit, offset)
    return Page[TelemetryBin](
        items=[TelemetryBin.model_validate(r, from_attributes=True) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/turbines/{turbine_id}/power-curve", response_model=PowerCurve)
def turbine_power_curve(
    turbine_id: uuid.UUID,
    connection: Conn,
    state: State,
    start: From = None,
    end: To = None,
    limit: Annotated[int, Query(ge=1, description="Neueste Bins im Zeitraum")] = 2000,
) -> PowerCurve:
    _require_turbine(connection, turbine_id)
    check_limit(limit, state)
    curve = analysis_repo.reference_curve(connection, turbine_id)
    rows = read.power_curve_bins(connection, turbine_id, start, end, limit)
    truncated = len(rows) > limit
    rows = rows[-limit:]
    return PowerCurve(
        turbine_id=turbine_id,
        rated_power_kw=curve.rated_power_kw,
        reference=[
            CurvePoint(wind_speed_ms=w, power_kw=p)
            for w, p in zip(curve.wind_speeds, curve.powers, strict=True)
        ],
        points=[
            PowerCurvePoint(
                timestamp=r.timestamp,
                wind_speed_ms=r.wind_speed_ms,
                active_power_kw=r.active_power_kw,
                expected_power_kw=curve.expected_power(r.wind_speed_ms),
                is_valid=r.is_valid,
                filter_reason=r.filter_reason,
                deviation_pct=r.deviation_pct,
            )
            for r in rows
        ],
        truncated=truncated,
    )

"""GET /api/v1/park/daily: daily energy, availability and deviation per turbine (M10)."""

from collections import defaultdict
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AwareDatetime
from sqlalchemy import Connection

from app.analysis.park import BinSample, daily_stats
from app.api.deps import get_connection, get_state
from app.repositories import analysis as analysis_repo
from app.repositories import read
from app.schemas.api import DailyStats, ParkDaily, TurbineDaily

if TYPE_CHECKING:
    from app.api.main import AppState

router = APIRouter(tags=["park"])

Conn = Annotated[Connection, Depends(get_connection)]
State = Annotated["AppState", Depends(get_state)]


@router.get("/park/daily", response_model=ParkDaily)
def park_daily(
    connection: Conn,
    state: State,
    start: Annotated[
        AwareDatetime | None, Query(alias="from", description="Inklusive, ISO-8601")
    ] = None,
    end: Annotated[
        AwareDatetime | None, Query(alias="to", description="Exklusive, ISO-8601")
    ] = None,
) -> ParkDaily:
    """Je Turbine und UTC-Tag: Energie, Soll-Energie, Verlust, Verfügbarkeit, Abweichung."""
    settings = state.settings
    end = end or datetime.now(UTC)
    start = start or end - timedelta(days=settings.park_daily_default_days)
    if start >= end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "from must be before to")
    if end - start > timedelta(days=settings.park_daily_max_days):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"range must not exceed {settings.park_daily_max_days} days",
        )

    bins: dict[Any, list[BinSample]] = defaultdict(list)
    for row in read.park_bins(connection, start, end):
        bins[row.turbine_id].append(
            BinSample(
                timestamp=row.timestamp,
                wind_speed_ms=row.wind_speed_ms,
                active_power_kw=row.active_power_kw,
                status_flag=row.status_flag,
                is_valid=row.is_valid,
                deviation_pct=row.deviation_pct,
            )
        )

    turbines = []
    for turbine in read.turbines(connection):
        days = (
            daily_stats(
                bins[turbine.id],
                analysis_repo.reference_curve(connection, turbine.id),
                settings.bin_size_s,
            )
            if bins[turbine.id]
            else []
        )
        turbines.append(
            TurbineDaily(
                turbine_id=turbine.id,
                name=turbine.name,
                rated_power_kw=turbine.rated_power_kw,
                days=[DailyStats(**asdict(day)) for day in days],
            )
        )
    return ParkDaily(start=start, end=end, turbines=turbines)

"""GET /api/v1/turbines/{id}/insights: figures for the turbine cockpit (M11)."""

import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AwareDatetime
from sqlalchemy import Connection

from app.analysis.insights import InsightBin, InsightConfig, turbine_insights
from app.api.deps import get_connection, get_state
from app.diagnostics.texts import ROOT_CAUSES
from app.repositories import analysis as analysis_repo
from app.repositories import read
from app.schemas.api import InsightLimits, TurbineInsights

if TYPE_CHECKING:
    from app.api.main import AppState

router = APIRouter(tags=["turbines"])

Conn = Annotated[Connection, Depends(get_connection)]
State = Annotated["AppState", Depends(get_state)]

RULE_BY_CAUSE = {text: rule for rule, text in ROOT_CAUSES.items()}


@router.get("/turbines/{turbine_id}/insights", response_model=TurbineInsights)
def turbine_insights_view(
    turbine_id: uuid.UUID,
    connection: Conn,
    state: State,
    start: Annotated[
        AwareDatetime | None, Query(alias="from", description="Inklusive, ISO-8601")
    ] = None,
    end: Annotated[
        AwareDatetime | None, Query(alias="to", description="Exklusive, ISO-8601")
    ] = None,
) -> TurbineInsights:
    """Tacho, IEC-Zeitanteile, Verluste, Tageswerte, Heatmap und Komponentenzustand."""
    settings = state.settings
    end = end or datetime.now(UTC)
    start = start or end - timedelta(days=settings.insights_default_days)
    if start >= end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "from must be before to")
    if end - start > timedelta(days=settings.insights_max_days):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"range must not exceed {settings.insights_max_days} days",
        )
    turbine = read.turbine_master(connection, turbine_id)
    if turbine is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"turbine {turbine_id} not found")

    config = InsightConfig(
        bin_size_s=settings.bin_size_s,
        deviation_threshold_pct=settings.deviation_threshold_pct,
        cut_out_speed_ms=turbine.cut_out_speed_ms,
        warn_generator_c=settings.diag_gen_temp_max_c,
        warn_main_bearing_c=settings.temp_warn_main_bearing_c,
        warn_gearbox_oil_c=settings.temp_warn_gearbox_oil_c,
    )
    bins = [
        InsightBin(**row._asdict()) for row in read.insight_bins(connection, turbine_id, start, end)
    ]
    rules = [
        RULE_BY_CAUSE[cause]
        for cause in read.open_event_root_causes(connection, turbine_id)
        if cause in RULE_BY_CAUSE
    ]
    result = turbine_insights(
        bins, analysis_repo.reference_curve(connection, turbine_id), config, rules
    )
    body = asdict(result)
    return TurbineInsights(
        turbine_id=turbine.id,
        name=turbine.name,
        rated_power_kw=turbine.rated_power_kw,
        start=start,
        end=end,
        limits=InsightLimits(
            deviation_threshold_pct=config.deviation_threshold_pct,
            generator_warn_c=config.warn_generator_c,
            main_bearing_warn_c=config.warn_main_bearing_c,
            gearbox_oil_warn_c=config.warn_gearbox_oil_c,
        ),
        **body,
    )

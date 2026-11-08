"""Response models of the read API (SPEC §6). Timestamps are ISO-8601 with time zone."""

import uuid
from datetime import datetime

from pydantic import AwareDatetime, BaseModel, Field

from app.api.status import TrafficLight
from app.core.enums import EventStatus, FilterReason, Severity, StatusFlag

# One curve point model for seed, reference curve and created turbines (M9)
from app.seed.parsing import CurvePoint as CurvePoint


class EventSummary(BaseModel):
    id: uuid.UUID
    turbine_id: uuid.UUID
    turbine_name: str
    start_time: AwareDatetime
    end_time: AwareDatetime | None
    status: EventStatus
    severity: Severity
    deviation_pct: float = Field(description="Maximum des Fenster-Mittels über die Laufzeit")
    reopen_count: int = Field(description="Wie oft das Event kurz unterbrochen war")


class Diagnosis(BaseModel):
    root_cause: str
    confidence_score: float
    indicator_details: str
    created_at: AwareDatetime


class EventDetail(EventSummary):
    diagnoses: list[Diagnosis] = Field(description="Absteigend nach Konfidenz")


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class TurbineOverview(BaseModel):
    id: uuid.UUID
    name: str
    location: str
    rated_power_kw: float
    traffic_light: TrafficLight
    latest_sample_at: AwareDatetime | None = Field(description="Event-Time des letzten Samples")
    latest_received_at: AwareDatetime | None
    latest_bin_at: AwareDatetime | None
    current_deviation_pct: float | None = Field(description="Letzter bewertbarer Bin")
    open_event: EventSummary | None


class TurbineList(BaseModel):
    items: list[TurbineOverview]
    backfill_running: bool = Field(
        description="Simulator spielt noch Historie ein; 'grey' ist dann erwartet"
    )


class TelemetryBin(BaseModel):
    timestamp: AwareDatetime
    wind_speed_ms: float
    active_power_kw: float
    pitch_angle_deg: float
    generator_temp_c: float
    yaw_error_deg: float
    status_flag: StatusFlag
    sample_count: int
    is_valid: bool
    filter_reason: FilterReason | None
    deviation_pct: float | None


class PowerCurvePoint(BaseModel):
    timestamp: AwareDatetime
    wind_speed_ms: float
    active_power_kw: float
    expected_power_kw: float
    is_valid: bool
    filter_reason: FilterReason | None
    deviation_pct: float | None


class PowerCurve(BaseModel):
    turbine_id: uuid.UUID
    rated_power_kw: float
    reference: list[CurvePoint]
    points: list[PowerCurvePoint]
    truncated: bool = Field(description="True, wenn mehr Bins existieren als geliefert")


class QueueStatus(BaseModel):
    name: str
    messages: int | None


class TurbinePipeline(BaseModel):
    turbine_id: uuid.UUID
    name: str
    latest_bin_at: datetime | None
    latest_received_at: datetime | None


class PipelineStatus(BaseModel):
    broker_available: bool
    broker_error: str | None
    queue: QueueStatus
    dead_letter_queue: QueueStatus
    turbines: list[TurbinePipeline]

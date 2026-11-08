"""Protective filters per raw sample (SPEC §5.1). Pure.

Wind filters apply regardless of the status flag. When several reasons apply,
the first one in FILTER_PRIORITY wins; the same order breaks ties when picking
the most common reason of an invalid bin.
"""

from dataclasses import dataclass
from datetime import datetime

from app.core.enums import FilterReason, StatusFlag

FILTER_PRIORITY = (
    FilterReason.STORM,
    FilterReason.LOW_WIND,
    FilterReason.FAULT,
    FilterReason.STATUS,
)

_STATUS_FILTERED = frozenset({StatusFlag.STOPPED, StatusFlag.MAINTENANCE, StatusFlag.CURTAILED})


@dataclass(frozen=True)
class TurbineLimits:
    cut_in_speed_ms: float
    cut_out_speed_ms: float


@dataclass(frozen=True)
class RawSample:
    timestamp: datetime
    wind_speed_ms: float
    active_power_kw: float
    pitch_angle_deg: float
    generator_temp_c: float
    yaw_error_deg: float
    status_flag: StatusFlag
    # Optional SCADA quantities (M10), display only
    wind_direction_deg: float | None = None
    rotor_speed_rpm: float | None = None
    ambient_temp_c: float | None = None
    main_bearing_temp_c: float | None = None
    gearbox_oil_temp_c: float | None = None


def filter_reason(sample: RawSample, limits: TurbineLimits) -> FilterReason | None:
    """Why the sample must not enter the bin average, or None if it is usable."""
    if sample.wind_speed_ms > limits.cut_out_speed_ms:
        return FilterReason.STORM
    if sample.wind_speed_ms < limits.cut_in_speed_ms:
        return FilterReason.LOW_WIND
    if sample.status_flag is StatusFlag.FAULT:
        return FilterReason.FAULT
    if sample.status_flag in _STATUS_FILTERED:
        return FilterReason.STATUS
    return None

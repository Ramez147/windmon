"""Telemetry message validation (SPEC §4).

Pure: everything that is not in the message itself (the turbine registry, the
current time and the plausibility limits) is passed in as `ValidationContext`.
The same validator is used by the AMQP consumer and `POST /ingest/telemetry`.

Range checks run as per-field validators (not one model validator) so that type
errors and range errors of different fields are reported together.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
)

from app.core.config import Settings
from app.core.enums import StatusFlag


@dataclass(frozen=True)
class TurbineInfo:
    rated_power_kw: float


@dataclass(frozen=True)
class ValidationLimits:
    """Inclusive plausibility bounds; values come from Settings (SPEC §4)."""

    wind_speed_min_ms: float
    wind_speed_max_ms: float
    power_min_kw: float
    power_max_rated_factor: float
    pitch_min_deg: float
    pitch_max_deg: float
    generator_temp_min_c: float
    generator_temp_max_c: float
    yaw_error_min_deg: float
    yaw_error_max_deg: float
    rotor_speed_max_rpm: float
    ambient_temp_min_c: float
    ambient_temp_max_c: float
    max_future_skew: timedelta

    @classmethod
    def from_settings(cls, settings: Settings) -> "ValidationLimits":
        return cls(
            wind_speed_min_ms=settings.validation_wind_speed_min_ms,
            wind_speed_max_ms=settings.validation_wind_speed_max_ms,
            power_min_kw=settings.validation_power_min_kw,
            power_max_rated_factor=settings.validation_power_max_rated_factor,
            pitch_min_deg=settings.validation_pitch_min_deg,
            pitch_max_deg=settings.validation_pitch_max_deg,
            generator_temp_min_c=settings.validation_generator_temp_min_c,
            generator_temp_max_c=settings.validation_generator_temp_max_c,
            yaw_error_min_deg=settings.validation_yaw_error_min_deg,
            yaw_error_max_deg=settings.validation_yaw_error_max_deg,
            rotor_speed_max_rpm=settings.validation_rotor_speed_max_rpm,
            ambient_temp_min_c=settings.validation_ambient_temp_min_c,
            ambient_temp_max_c=settings.validation_ambient_temp_max_c,
            max_future_skew=timedelta(seconds=settings.validation_max_future_s),
        )


@dataclass(frozen=True)
class ValidationContext:
    turbines: Mapping[uuid.UUID, TurbineInfo]
    now: datetime
    limits: ValidationLimits


class TelemetryValidationError(ValueError):
    """Message rejected; `reason` is a single line suitable for the DLQ header."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        self.reason = "; ".join(errors)
        super().__init__(self.reason)


def _context(info: ValidationInfo) -> ValidationContext:
    if not isinstance(info.context, ValidationContext):
        raise ValueError("validation context required (turbine registry, clock, limits)")
    return info.context


def _check_range(value: float, low: float, high: float) -> float:
    if not low <= value <= high:
        raise ValueError(f"{value} outside allowed range [{low}, {high}]")
    return value


class TelemetryMessage(BaseModel):
    # strict: no str->float or bool->float coercion; ints are still accepted as floats
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, allow_inf_nan=False)

    turbine_id: uuid.UUID
    # Not strict: the before-validator already restricts input to strings, which
    # strict mode would reject after that hand-over
    timestamp: Annotated[AwareDatetime, Field(strict=False)]
    wind_speed_ms: float
    active_power_kw: float
    pitch_angle_deg: float
    generator_temp_c: float
    yaw_error_deg: float
    status_flag: StatusFlag
    # Optional SCADA quantities (M10): missing or null is valid
    wind_direction_deg: float | None = None
    rotor_speed_rpm: float | None = None
    ambient_temp_c: float | None = None
    main_bearing_temp_c: float | None = None
    gearbox_oil_temp_c: float | None = None

    @field_validator("turbine_id")
    @classmethod
    def _known_turbine(cls, value: uuid.UUID, info: ValidationInfo) -> uuid.UUID:
        if value not in _context(info).turbines:
            raise ValueError(f"unknown turbine {value}")
        return value

    @field_validator("timestamp", mode="before")
    @classmethod
    def _iso_string_only(cls, value: Any) -> Any:
        # Pydantic would also accept Unix numbers; the spec requires ISO-8601 with zone
        if not isinstance(value, str):
            raise ValueError("timestamp must be an ISO-8601 string with timezone")
        return value

    @field_validator("timestamp")
    @classmethod
    def _not_too_far_in_future(cls, value: datetime, info: ValidationInfo) -> datetime:
        context = _context(info)
        latest = context.now + context.limits.max_future_skew
        if value > latest:
            raise ValueError(
                f"timestamp {value.isoformat()} is more than "
                f"{context.limits.max_future_skew} in the future (now {context.now.isoformat()})"
            )
        return value.astimezone(UTC)

    @field_validator("wind_speed_ms")
    @classmethod
    def _wind_range(cls, value: float, info: ValidationInfo) -> float:
        limits = _context(info).limits
        return _check_range(value, limits.wind_speed_min_ms, limits.wind_speed_max_ms)

    @field_validator("active_power_kw")
    @classmethod
    def _power_range(cls, value: float, info: ValidationInfo) -> float:
        context = _context(info)
        turbine = context.turbines.get(info.data.get("turbine_id"))  # type: ignore[arg-type]
        if turbine is None:
            # Unknown turbine is reported on turbine_id; only the lower bound applies here
            high = float("inf")
        else:
            high = context.limits.power_max_rated_factor * turbine.rated_power_kw
        return _check_range(value, context.limits.power_min_kw, high)

    @field_validator("pitch_angle_deg")
    @classmethod
    def _pitch_range(cls, value: float, info: ValidationInfo) -> float:
        limits = _context(info).limits
        return _check_range(value, limits.pitch_min_deg, limits.pitch_max_deg)

    @field_validator("generator_temp_c")
    @classmethod
    def _temp_range(cls, value: float, info: ValidationInfo) -> float:
        limits = _context(info).limits
        return _check_range(value, limits.generator_temp_min_c, limits.generator_temp_max_c)

    @field_validator("yaw_error_deg")
    @classmethod
    def _yaw_range(cls, value: float, info: ValidationInfo) -> float:
        limits = _context(info).limits
        return _check_range(value, limits.yaw_error_min_deg, limits.yaw_error_max_deg)

    @field_validator("wind_direction_deg")
    @classmethod
    def _direction_range(cls, value: float | None) -> float | None:
        if value is not None and not 0 <= value < 360:
            raise ValueError(f"{value} outside allowed range [0, 360)")
        return value

    @field_validator("rotor_speed_rpm")
    @classmethod
    def _rotor_range(cls, value: float | None, info: ValidationInfo) -> float | None:
        if value is None:
            return None
        return _check_range(value, 0.0, _context(info).limits.rotor_speed_max_rpm)

    @field_validator("ambient_temp_c")
    @classmethod
    def _ambient_range(cls, value: float | None, info: ValidationInfo) -> float | None:
        if value is None:
            return None
        limits = _context(info).limits
        return _check_range(value, limits.ambient_temp_min_c, limits.ambient_temp_max_c)

    @field_validator("main_bearing_temp_c", "gearbox_oil_temp_c")
    @classmethod
    def _component_temp_range(cls, value: float | None, info: ValidationInfo) -> float | None:
        """Component temperatures share the generator sensor range (M11)."""
        if value is None:
            return None
        limits = _context(info).limits
        return _check_range(value, limits.generator_temp_min_c, limits.generator_temp_max_c)


def _format_errors(exc: ValidationError) -> list[str]:
    errors = []
    for error in exc.errors(include_url=False):
        location = ".".join(str(part) for part in error["loc"]) or "message"
        message = error["msg"].removeprefix("Value error, ")
        errors.append(" ".join(f"{location}: {message}".split()))
    return errors


def validate_telemetry(raw: str | bytes, context: ValidationContext) -> TelemetryMessage:
    """Parse and validate one raw JSON message; raises TelemetryValidationError."""
    try:
        return TelemetryMessage.model_validate_json(raw, context=context)
    except ValidationError as exc:
        raise TelemetryValidationError(_format_errors(exc)) from exc

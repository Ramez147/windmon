"""Telemetry validator (SPEC §4): pure, context = turbine registry + clock + limits."""

import json
import time
import uuid
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from app.core.config import Settings
from app.core.enums import StatusFlag
from app.schemas.telemetry import (
    TelemetryMessage,
    TelemetryValidationError,
    TurbineInfo,
    ValidationContext,
    ValidationLimits,
    validate_telemetry,
)

T1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
UNKNOWN = uuid.UUID("00000000-0000-4000-8000-0000000000ff")
NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)
RATED_KW = 2000.0

# Spec values (SPEC §4); in production they come from Settings
LIMITS = ValidationLimits(
    wind_speed_min_ms=0.0,
    wind_speed_max_ms=60.0,
    power_min_kw=-50.0,
    power_max_rated_factor=1.2,
    pitch_min_deg=-5.0,
    pitch_max_deg=95.0,
    generator_temp_min_c=-40.0,
    generator_temp_max_c=200.0,
    yaw_error_min_deg=-180.0,
    yaw_error_max_deg=180.0,
    rotor_speed_max_rpm=30.0,
    ambient_temp_min_c=-40.0,
    ambient_temp_max_c=50.0,
    max_future_skew=timedelta(minutes=5),
)
CONTEXT = ValidationContext(
    turbines={T1: TurbineInfo(rated_power_kw=RATED_KW)}, now=NOW, limits=LIMITS
)


def payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "turbine_id": str(T1),
        "timestamp": "2026-11-03T11:59:50+00:00",
        "wind_speed_ms": 8.2,
        "active_power_kw": 950.5,
        "pitch_angle_deg": 0.5,
        "generator_temp_c": 61.0,
        "yaw_error_deg": -2.5,
        "status_flag": "OPERATING",
    }
    data.update(overrides)
    return data


def validate(data: dict[str, Any] | str, context: ValidationContext = CONTEXT) -> TelemetryMessage:
    raw = data if isinstance(data, str) else json.dumps(data)
    return validate_telemetry(raw, context)


def reasons_for(data: dict[str, Any] | str) -> str:
    with pytest.raises(TelemetryValidationError) as excinfo:
        validate(data)
    return excinfo.value.reason


# --- valid -----------------------------------------------------------------


def test_valid_message_is_parsed() -> None:
    message = validate(payload())

    assert message.model_dump() == {
        "turbine_id": T1,
        "timestamp": datetime(2026, 11, 3, 11, 59, 50, tzinfo=UTC),
        "wind_speed_ms": 8.2,
        "active_power_kw": 950.5,
        "pitch_angle_deg": 0.5,
        "generator_temp_c": 61.0,
        "yaw_error_deg": -2.5,
        "status_flag": StatusFlag.OPERATING,
        "wind_direction_deg": None,
        "rotor_speed_rpm": None,
        "ambient_temp_c": None,
        "main_bearing_temp_c": None,
        "gearbox_oil_temp_c": None,
    }


def test_valid_message_from_bytes() -> None:
    message = validate_telemetry(json.dumps(payload()).encode(), CONTEXT)

    assert message.turbine_id == T1


def test_integer_values_are_accepted_for_float_fields() -> None:
    message = validate(payload(wind_speed_ms=8, active_power_kw=0))

    assert message.wind_speed_ms == 8.0


def test_timestamp_with_other_offset_is_normalized_to_utc() -> None:
    message = validate(payload(timestamp="2026-11-03T12:59:50+01:00"))

    assert message.timestamp == datetime(2026, 11, 3, 11, 59, 50, tzinfo=UTC)
    assert message.timestamp.utcoffset() == timedelta(0)


def test_z_suffix_is_accepted() -> None:
    assert validate(payload(timestamp="2026-11-03T11:59:50Z")).timestamp.tzinfo is not None


def test_message_is_immutable() -> None:
    message = validate(payload())

    with pytest.raises(ValueError):
        message.wind_speed_ms = 1.0  # type: ignore[misc]


# --- spec cases (SPEC §10) -------------------------------------------------


def test_negative_wind_speed_is_invalid() -> None:
    assert "wind_speed_ms" in reasons_for(payload(wind_speed_ms=-0.1))


def test_missing_timestamp_is_invalid() -> None:
    data = payload()
    del data["timestamp"]

    assert "timestamp" in reasons_for(data)


def test_naive_timestamp_is_invalid() -> None:
    assert "timestamp" in reasons_for(payload(timestamp="2026-11-03T11:59:50"))


def test_unknown_status_flag_is_invalid() -> None:
    assert "status_flag" in reasons_for(payload(status_flag="RUNNING"))


def test_lowercase_status_flag_is_invalid() -> None:
    assert "status_flag" in reasons_for(payload(status_flag="operating"))


def test_unknown_turbine_is_invalid() -> None:
    assert "unknown turbine" in reasons_for(payload(turbine_id=str(UNKNOWN)))


def test_validation_is_faster_than_200_ms() -> None:
    raw = json.dumps(payload())

    start = time.perf_counter()
    validate_telemetry(raw, CONTEXT)
    elapsed = time.perf_counter() - start

    assert elapsed < 0.2


# --- NaN / Inf -------------------------------------------------------------

FLOAT_FIELDS = [
    "wind_speed_ms",
    "active_power_kw",
    "pitch_angle_deg",
    "generator_temp_c",
    "yaw_error_deg",
]


@pytest.mark.parametrize("field", FLOAT_FIELDS)
@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e400"])
def test_nan_and_inf_are_invalid(field: str, token: str) -> None:
    # json.dumps cannot produce these, so splice the raw token into the JSON text
    raw = json.dumps(payload(**{field: "__TOKEN__"})).replace('"__TOKEN__"', token)

    assert field in reasons_for(raw)


@pytest.mark.parametrize("value", ["NaN", "inf"])
def test_nan_as_string_is_invalid(value: str) -> None:
    assert "wind_speed_ms" in reasons_for(payload(wind_speed_ms=value))


# --- timestamp bounds ------------------------------------------------------


def test_timestamp_exactly_five_minutes_in_future_is_valid() -> None:
    at_limit = (NOW + timedelta(minutes=5)).isoformat()

    assert validate(payload(timestamp=at_limit)).timestamp == NOW + timedelta(minutes=5)


def test_timestamp_just_over_five_minutes_in_future_is_invalid() -> None:
    over = (NOW + timedelta(minutes=5, microseconds=1)).isoformat()

    assert "future" in reasons_for(payload(timestamp=over))


def test_future_limit_uses_context_clock() -> None:
    ts = (NOW + timedelta(minutes=10)).isoformat()
    later = ValidationContext(
        turbines=CONTEXT.turbines, now=NOW + timedelta(minutes=6), limits=LIMITS
    )

    assert validate(payload(timestamp=ts), later).timestamp == NOW + timedelta(minutes=10)


def test_future_limit_respects_offsets() -> None:
    # 12:04:59+00:00 is in range; the same instant written in +02:00 must be too
    in_range = (NOW + timedelta(minutes=4, seconds=59)).astimezone(timezone(timedelta(hours=2)))

    assert validate(payload(timestamp=in_range.isoformat())).timestamp.tzinfo == UTC


def test_old_timestamp_is_valid() -> None:
    # Backfill sends 8 days of history; there is no lower bound
    old = (NOW - timedelta(days=8)).isoformat()

    assert validate(payload(timestamp=old)).timestamp == NOW - timedelta(days=8)


@pytest.mark.parametrize("value", [1762171190, 1762171190.0, None, "", "yesterday", "2026-11-03"])
def test_non_iso_timestamps_are_invalid(value: Any) -> None:
    assert "timestamp" in reasons_for(payload(timestamp=value))


# --- power bounds (depend on rated power) ----------------------------------


def test_power_exactly_at_rated_factor_is_valid() -> None:
    assert validate(payload(active_power_kw=2400.0)).active_power_kw == 2400.0


def test_power_just_above_rated_factor_is_invalid() -> None:
    assert "active_power_kw" in reasons_for(payload(active_power_kw=2400.001))


def test_power_limit_follows_turbine_rated_power() -> None:
    small = ValidationContext(
        turbines={T1: TurbineInfo(rated_power_kw=1000.0)}, now=NOW, limits=LIMITS
    )

    with pytest.raises(TelemetryValidationError):
        validate(payload(active_power_kw=1200.5), small)
    assert validate(payload(active_power_kw=1200.0), small).active_power_kw == 1200.0


def test_power_exactly_at_minimum_is_valid() -> None:
    assert validate(payload(active_power_kw=-50.0)).active_power_kw == -50.0


def test_power_below_minimum_is_invalid() -> None:
    assert "active_power_kw" in reasons_for(payload(active_power_kw=-50.001))


# --- other range bounds (inclusive) ----------------------------------------


@pytest.mark.parametrize(
    ("field", "low", "high"),
    [
        ("wind_speed_ms", 0.0, 60.0),
        ("pitch_angle_deg", -5.0, 95.0),
        ("generator_temp_c", -40.0, 200.0),
        ("yaw_error_deg", -180.0, 180.0),
    ],
)
def test_range_bounds_are_inclusive(field: str, low: float, high: float) -> None:
    assert getattr(validate(payload(**{field: low})), field) == low
    assert getattr(validate(payload(**{field: high})), field) == high
    assert field in reasons_for(payload(**{field: low - 0.001}))
    assert field in reasons_for(payload(**{field: high + 0.001}))


# --- strictness ------------------------------------------------------------


def test_unknown_field_is_invalid() -> None:
    assert "nacelle_position_deg" in reasons_for(payload(nacelle_position_deg=14.2))


@pytest.mark.parametrize("value", ["8.2", True, None, [8.2]])
def test_non_numeric_float_values_are_invalid(value: Any) -> None:
    assert "wind_speed_ms" in reasons_for(payload(wind_speed_ms=value))


@pytest.mark.parametrize("value", ["not-a-uuid", 42, None])
def test_malformed_turbine_id_is_invalid(value: Any) -> None:
    assert "turbine_id" in reasons_for(payload(turbine_id=value))


@pytest.mark.parametrize("raw", ["", "{", "not json", "[]", "42", "null"])
def test_non_object_json_is_invalid(raw: str) -> None:
    reasons_for(raw)


def test_all_problems_are_reported_together() -> None:
    reason = reasons_for(payload(wind_speed_ms=-1, status_flag="RUNNING", extra_field=1))

    assert "wind_speed_ms" in reason
    assert "status_flag" in reason
    assert "extra_field" in reason


def test_range_and_registry_problems_are_reported_together() -> None:
    with pytest.raises(TelemetryValidationError) as excinfo:
        validate(payload(turbine_id=str(UNKNOWN), wind_speed_ms=99.0))

    assert len(excinfo.value.errors) == 2


def test_error_reason_is_single_line() -> None:
    reason = reasons_for(payload(wind_speed_ms=-1, pitch_angle_deg=100))

    assert "\n" not in reason


def test_limits_from_settings_default_to_spec_values(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        monkeypatch.setenv(key, "x")
    monkeypatch.setenv("RABBITMQ_USER", "x")
    monkeypatch.setenv("RABBITMQ_PASSWORD", "x")

    assert ValidationLimits.from_settings(Settings(_env_file=None)) == LIMITS


def test_limits_from_settings_are_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        monkeypatch.setenv(key, "x")
    monkeypatch.setenv("RABBITMQ_USER", "x")
    monkeypatch.setenv("RABBITMQ_PASSWORD", "x")
    monkeypatch.setenv("VALIDATION_MAX_FUTURE_S", "60")
    monkeypatch.setenv("VALIDATION_POWER_MAX_RATED_FACTOR", "1.1")

    limits = ValidationLimits.from_settings(Settings(_env_file=None))

    assert limits.max_future_skew == timedelta(minutes=1)
    assert limits.power_max_rated_factor == 1.1


def test_valid_object_cannot_be_built_without_context() -> None:
    with pytest.raises(ValueError, match="context"):
        TelemetryMessage.model_validate_json(json.dumps(payload()))

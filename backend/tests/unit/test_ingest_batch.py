import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.ingestion.batch import Rejected, classify_batch
from app.schemas.telemetry import TurbineInfo, ValidationContext, ValidationLimits

T1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
T2 = uuid.UUID("00000000-0000-4000-8000-000000000002")
NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)
CONTEXT = ValidationContext(
    turbines={T1: TurbineInfo(rated_power_kw=2000.0), T2: TurbineInfo(rated_power_kw=2000.0)},
    now=NOW,
    limits=ValidationLimits(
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
    ),
)


def body(**overrides: Any) -> bytes:
    data: dict[str, Any] = {
        "turbine_id": str(T1),
        "timestamp": "2026-11-03T11:00:00+00:00",
        "wind_speed_ms": 8.0,
        "active_power_kw": 900.0,
        "pitch_angle_deg": 0.0,
        "generator_temp_c": 60.0,
        "yaw_error_deg": 1.5,
        "status_flag": "OPERATING",
    }
    data.update(overrides)
    return json.dumps(data).encode()


def test_valid_messages_become_raw_telemetry_rows() -> None:
    result = classify_batch([body()], CONTEXT)

    assert result.rejected == []
    assert result.valid_rows == [
        {
            "turbine_id": T1,
            "timestamp": datetime(2026, 11, 3, 11, 0, tzinfo=UTC),
            "wind_speed_ms": 8.0,
            "active_power_kw": 900.0,
            "pitch_angle_deg": 0.0,
            "generator_temp_c": 60.0,
            "yaw_error_deg": 1.5,
            "status_flag": "OPERATING",
            "wind_direction_deg": None,
            "rotor_speed_rpm": None,
            "ambient_temp_c": None,
            "main_bearing_temp_c": None,
            "gearbox_oil_temp_c": None,
        }
    ]


def test_invalid_messages_are_rejected_with_index_and_reason() -> None:
    result = classify_batch([body(), body(wind_speed_ms=-1), b"not json"], CONTEXT)

    assert len(result.valid_rows) == 1
    assert [r.index for r in result.rejected] == [1, 2]
    assert "wind_speed_ms" in result.rejected[0].reason
    assert isinstance(result.rejected[1], Rejected)


def test_duplicates_within_a_batch_are_collapsed_to_the_first() -> None:
    result = classify_batch([body(), body(wind_speed_ms=9.0)], CONTEXT)

    assert len(result.valid_rows) == 1
    assert result.valid_rows[0]["wind_speed_ms"] == 8.0
    assert result.rejected == []


def test_same_timestamp_for_different_turbines_is_kept() -> None:
    result = classify_batch([body(), body(turbine_id=str(T2))], CONTEXT)

    assert len(result.valid_rows) == 2


def test_empty_batch() -> None:
    result = classify_batch([], CONTEXT)

    assert result.valid_rows == []
    assert result.rejected == []

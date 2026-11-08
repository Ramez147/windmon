"""Optional SCADA quantities (SPEC §3/§4/§5.1, M10): validation and bin aggregation."""

from datetime import timedelta
from typing import Any

import pytest

from app.core.enums import StatusFlag
from app.preprocessing.aggregation import BinConfig, aggregate_bin, circular_mean_deg
from app.preprocessing.filters import RawSample, TurbineLimits
from tests.unit.test_preprocessing import BIN
from tests.unit.test_telemetry_validation import payload, reasons_for, validate

LIMITS = TurbineLimits(cut_in_speed_ms=3.0, cut_out_speed_ms=25.0)
CONFIG = BinConfig(bin_size_s=600, expected_sample_interval_s=10, min_samples_per_bin_pct=70)


# --- validation --------------------------------------------------------------


def test_extras_are_optional() -> None:
    message = validate(payload())
    assert (message.wind_direction_deg, message.rotor_speed_rpm, message.ambient_temp_c) == (
        None,
        None,
        None,
    )


def test_extras_may_be_null() -> None:
    data = payload(wind_direction_deg=None, rotor_speed_rpm=None, ambient_temp_c=None)
    assert validate(data).rotor_speed_rpm is None


def test_extras_are_accepted() -> None:
    data = payload(wind_direction_deg=359.9, rotor_speed_rpm=14.2, ambient_temp_c=-3.5)
    message = validate(data)
    assert (message.wind_direction_deg, message.rotor_speed_rpm, message.ambient_temp_c) == (
        359.9,
        14.2,
        -3.5,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("wind_direction_deg", 360.0),
        ("wind_direction_deg", -0.1),
        ("rotor_speed_rpm", -1.0),
        ("rotor_speed_rpm", 30.1),
        ("ambient_temp_c", -40.1),
        ("ambient_temp_c", 50.1),
    ],
)
def test_extras_out_of_range_are_rejected(field: str, value: float) -> None:
    assert field in reasons_for(payload(**{field: value}))


def test_extras_must_be_numbers() -> None:
    assert "rotor_speed_rpm" in reasons_for(payload(rotor_speed_rpm="12"))


# --- aggregation ---------------------------------------------------------------


def sample(i: int, **extras: Any) -> RawSample:
    return RawSample(
        timestamp=BIN + timedelta(seconds=10 * i),
        wind_speed_ms=8.0,
        active_power_kw=900.0,
        pitch_angle_deg=0.0,
        generator_temp_c=60.0,
        yaw_error_deg=0.0,
        status_flag=StatusFlag.OPERATING,
        **extras,
    )


@pytest.mark.parametrize(
    ("angles", "expected"),
    [
        ([350.0, 10.0], 0.0),
        ([90.0, 180.0], 135.0),
        ([270.0], 270.0),
        ([10.0, 30.0, 20.0], 20.0),
    ],
)
def test_circular_mean(angles: list[float], expected: float) -> None:
    result = circular_mean_deg(angles)
    assert result is not None
    assert min(abs(result - expected), 360 - abs(result - expected)) == pytest.approx(0, abs=1e-9)
    assert 0 <= result < 360


def test_circular_mean_of_nothing_or_opposites_is_none() -> None:
    assert circular_mean_deg([]) is None
    assert circular_mean_deg([0.0, 180.0]) is None


def test_bin_averages_extras_with_circular_direction() -> None:
    samples = [
        sample(
            i,
            wind_direction_deg=350.0 if i % 2 else 10.0,
            rotor_speed_rpm=10.0 + (i % 2),
            ambient_temp_c=5.0,
        )
        for i in range(60)
    ]

    result = aggregate_bin(samples[0].timestamp, samples, LIMITS, CONFIG)

    assert result is not None
    assert result.wind_direction_deg is not None
    assert min(result.wind_direction_deg, 360 - result.wind_direction_deg) == pytest.approx(
        0, abs=1e-9
    )
    assert result.rotor_speed_rpm == pytest.approx(10.5)
    assert result.ambient_temp_c == pytest.approx(5.0)


def test_bin_without_extras_stores_null() -> None:
    samples = [sample(i) for i in range(60)]

    result = aggregate_bin(samples[0].timestamp, samples, LIMITS, CONFIG)

    assert result is not None
    assert (result.wind_direction_deg, result.rotor_speed_rpm, result.ambient_temp_c) == (
        None,
        None,
        None,
    )


def test_bin_averages_only_samples_that_carry_the_value() -> None:
    samples = [sample(i, rotor_speed_rpm=12.0 if i < 10 else None) for i in range(60)]

    result = aggregate_bin(samples[0].timestamp, samples, LIMITS, CONFIG)

    assert result is not None
    assert result.rotor_speed_rpm == pytest.approx(12.0)


# --- component temperatures (M11) --------------------------------------------


def test_component_temperatures_are_optional_and_accepted() -> None:
    assert validate(payload()).gearbox_oil_temp_c is None
    message = validate(payload(main_bearing_temp_c=41.5, gearbox_oil_temp_c=68.0))
    assert (message.main_bearing_temp_c, message.gearbox_oil_temp_c) == (41.5, 68.0)


@pytest.mark.parametrize("field", ["main_bearing_temp_c", "gearbox_oil_temp_c"])
@pytest.mark.parametrize("value", [-40.1, 200.1])
def test_component_temperatures_use_the_generator_range(field: str, value: float) -> None:
    assert field in reasons_for(payload(**{field: value}))


def test_bin_averages_component_temperatures_present_only() -> None:
    samples = [
        sample(i, main_bearing_temp_c=40.0 + (i % 2), gearbox_oil_temp_c=None if i < 30 else 70.0)
        for i in range(60)
    ]
    result = aggregate_bin(samples[0].timestamp, samples, LIMITS, CONFIG)
    assert result is not None
    assert result.main_bearing_temp_c == pytest.approx(40.5)
    assert result.gearbox_oil_temp_c == pytest.approx(70.0)

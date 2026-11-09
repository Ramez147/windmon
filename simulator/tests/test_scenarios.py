"""Fault scenarios and events (SPEC §7): T2 yaw, T3 soiling, T4 pitch, storm, gusts."""

import math
from datetime import UTC, datetime, timedelta
from statistics import fmean
from typing import Any

import pytest

from windsim.config import SimSettings
from windsim.model import ParkModel
from windsim.seed import TurbineSpec

START = datetime(2026, 10, 26, 0, 0, tzinfo=UTC)
DAY = timedelta(days=1)


def calm(settings: SimSettings, **overrides: Any) -> SimSettings:
    """Constant 8 m/s, no gusts, no storm: isolates one scenario effect."""
    values: dict[str, Any] = {
        "sim_wind_std_ms": 0.0,
        "sim_wind_turbine_std_ms": 0.0,
        "sim_wind_diurnal_amplitude_ms": 0.0,
        "sim_wind_mean_ms": 8.0,
        "sim_gusts_per_day": 0.0,
        "sim_storm_day": 99.0,
        "sim_power_noise_pct": 0.0,
        "sim_faults_per_day": 0.0,
        "sim_maintenance_duration_h": 0.0,
    }
    values.update(overrides)
    return settings.model_copy(update=values)


def samples_at(model: ParkModel, t: datetime, n: int = 60) -> list[list[dict[str, Any]]]:
    return [model.step(t + timedelta(seconds=10 * i)) for i in range(n)]


def model_at(settings: SimSettings, turbines: list[TurbineSpec], day: float) -> ParkModel:
    model = ParkModel(settings, turbines)
    model.begin(START)
    return model


def mean_of(rows: list[list[dict[str, Any]]], index: int, key: str) -> float:
    return fmean(r[index][key] for r in rows)


P8 = 910.0  # curve at 8 m/s


def test_t2_yaw_error_starts_on_day_six_with_cos3_loss(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    model = model_at(calm(settings), turbines, 6)
    before = samples_at(model, START + 5 * DAY - timedelta(minutes=20))
    after = samples_at(model, START + 5 * DAY + timedelta(hours=1))

    assert abs(mean_of(before, 1, "yaw_error_deg")) < 1.5
    assert mean_of(after, 1, "yaw_error_deg") == pytest.approx(20.0, abs=1.0)
    expected = P8 * math.cos(math.radians(20)) ** 3
    assert mean_of(after, 1, "active_power_kw") == pytest.approx(expected, rel=0.01)
    assert mean_of(after, 0, "active_power_kw") == pytest.approx(P8, rel=0.01)


def test_t3_soiling_ramps_linearly_then_stays_constant(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    model = model_at(calm(settings), turbines, 1)
    at = {day: samples_at(model, START + day * DAY, n=6) for day in (0, 4, 8, 9)}

    loss = {d: 1 - mean_of(rows, 2, "active_power_kw") / P8 for d, rows in at.items()}
    assert loss[0] == pytest.approx(0.0, abs=0.01)
    assert loss[4] == pytest.approx(0.075, abs=0.01)
    assert loss[8] == pytest.approx(0.15, abs=0.01)
    assert loss[9] == pytest.approx(0.15, abs=0.01)


def test_t4_pitch_offset_from_day_seven_costs_twenty_percent(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    model = model_at(calm(settings), turbines, 7)
    before = samples_at(model, START + 6 * DAY - timedelta(minutes=20), n=6)
    after = samples_at(model, START + 6 * DAY + timedelta(hours=1))

    assert abs(mean_of(before, 3, "pitch_angle_deg")) < 0.5
    assert mean_of(after, 3, "pitch_angle_deg") == pytest.approx(8.0, abs=0.3)
    assert 1 - mean_of(after, 3, "active_power_kw") / P8 == pytest.approx(0.20, abs=0.01)


def test_t4_loss_also_applies_above_rated_wind(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    model = model_at(calm(settings, sim_wind_mean_ms=15.0), turbines, 7)
    after = samples_at(model, START + 7 * DAY, n=6)

    assert mean_of(after, 3, "active_power_kw") == pytest.approx(1600.0, rel=0.01)


def test_storm_on_day_five_stops_all_turbines_with_zero_power(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    model = model_at(calm(settings, sim_storm_day=5.0), turbines, 5)
    storm = samples_at(model, START + 4 * DAY + timedelta(hours=13), n=6)
    after = samples_at(model, START + 4 * DAY + timedelta(hours=15, minutes=1), n=6)

    assert all(
        s["status_flag"] == "STOPPED" and s["active_power_kw"] == 0.0 for r in storm for s in r
    )
    assert all(s["wind_speed_ms"] > 25 for r in storm for s in r)
    assert all(s["status_flag"] == "OPERATING" for r in after for s in r)


@pytest.mark.parametrize("drop", [15.0, 30.0], ids=["default_15", "stress_30"])
def test_gusts_drop_power_on_all_turbines_for_three_minutes(
    settings: SimSettings, turbines: list[TurbineSpec], drop: float
) -> None:
    model = model_at(calm(settings, sim_gusts_per_day=40.0, sim_gust_drop_pct=drop), turbines, 1)
    rows = samples_at(model, START, n=6 * 60 * 24)

    assert model.gust_starts
    first = model.gust_starts[0]
    index = int((first - START).total_seconds() // 10)
    during = rows[index : index + 18]
    for row in during:
        assert row[0]["active_power_kw"] == pytest.approx(P8 * (1 - drop / 100), rel=0.02)
        assert row[3]["active_power_kw"] == pytest.approx(P8 * (1 - drop / 100), rel=0.02)


def test_gust_drop_default_is_the_acceptance_case(settings: SimSettings) -> None:
    # SPEC §5.2: "15 % for < 5 min" must not alarm; 30 % is kept as a stress test
    assert settings.sim_gust_drop_pct == 15.0


def test_gusts_happen_several_times_a_day_on_average(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    model = model_at(calm(settings, sim_gusts_per_day=4.0), turbines, 1)
    samples_at(model, START, n=6 * 60 * 24 * 8)

    assert 20 <= len(model.gust_starts) <= 45

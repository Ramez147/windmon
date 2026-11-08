"""Additional SCADA quantities (SPEC §7, M10): wind direction, rotor speed, ambient temp."""

import math
from datetime import UTC, datetime, timedelta
from statistics import fmean
from typing import Any

import pytest

from windsim.config import SimSettings
from windsim.model import ParkModel
from windsim.seed import TurbineSpec

START = datetime(2026, 10, 26, tzinfo=UTC)
BASE_FIELDS = (
    "wind_speed_ms",
    "active_power_kw",
    "pitch_angle_deg",
    "generator_temp_c",
    "yaw_error_deg",
    "status_flag",
)


def run(settings: SimSettings, turbines: list[TurbineSpec], hours: float) -> list[dict[str, Any]]:
    model = ParkModel(settings, turbines)
    model.begin(START)
    steps = int(hours * 3600 / settings.sim_sample_interval_s)
    return [
        s
        for i in range(steps)
        for s in model.step(START + timedelta(seconds=settings.sim_sample_interval_s * i))
    ]


def circular_mean(angles: list[float]) -> float:
    sin = fmean(math.sin(math.radians(a)) for a in angles)
    cos = fmean(math.cos(math.radians(a)) for a in angles)
    return math.degrees(math.atan2(sin, cos)) % 360


def test_extras_do_not_change_wind_power_or_scenarios(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    """Own random stream: changing extra parameters leaves the existing fields untouched."""
    other = settings.model_copy(
        update={
            "sim_wind_direction_std_deg": 90.0,
            "sim_rotor_noise_std_rpm": 2.0,
            "sim_ambient_temp_noise_std_c": 3.0,
        }
    )
    a = run(settings, turbines, 6)
    b = run(other, turbines, 6)

    assert [{k: s[k] for k in BASE_FIELDS} for s in a] == [
        {k: s[k] for k in BASE_FIELDS} for s in b
    ]
    assert [s["wind_direction_deg"] for s in a] != [s["wind_direction_deg"] for s in b]


def test_wind_direction_range_and_prevailing_direction(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    samples = run(settings, turbines[:1], 24 * 8)
    directions = [s["wind_direction_deg"] for s in samples]

    assert all(0 <= d < 360 for d in directions)
    mean = circular_mean(directions)
    assert min(abs(mean - 240), 360 - abs(mean - 240)) < 30
    assert max(directions) - min(directions) > 30  # it does vary


def test_turbines_see_nearly_the_same_direction(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    samples = run(settings, turbines, 2)
    by_time: dict[str, list[float]] = {}
    for s in samples:
        by_time.setdefault(s["timestamp"], []).append(s["wind_direction_deg"])

    spreads: list[float] = []
    for values in by_time.values():
        mean = circular_mean(values)
        spreads.extend(min(abs(v - mean), 360 - abs(v - mean)) for v in values)
    assert max(spreads) < 6 * settings.sim_wind_direction_turbine_std_deg


def test_rotor_speed_follows_wind_and_stops_in_storm(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    s = settings
    samples = run(settings, turbines[:1], 24 * 8)  # includes the storm on day 5
    cut_in = turbines[0].cut_in_speed_ms
    rated_wind = turbines[0].curve.rated_wind_ms
    noise = 4 * s.sim_rotor_noise_std_rpm

    stopped = [x for x in samples if x["status_flag"] == "STOPPED"]
    assert stopped and all(x["rotor_speed_rpm"] == 0.0 for x in stopped)

    operating = [x for x in samples if x["status_flag"] == "OPERATING"]
    assert all(0 <= x["rotor_speed_rpm"] <= s.sim_rotor_rated_rpm + noise for x in operating)
    above_rated = [x for x in operating if x["wind_speed_ms"] > rated_wind + 1]
    assert above_rated
    assert fmean(x["rotor_speed_rpm"] for x in above_rated) == pytest.approx(
        s.sim_rotor_rated_rpm, abs=0.2
    )
    below_cut_in = [x for x in operating if x["wind_speed_ms"] < cut_in]
    assert below_cut_in
    assert all(x["rotor_speed_rpm"] < s.sim_rotor_min_rpm + noise for x in below_cut_in)


def test_ambient_temperature_has_a_daily_cycle(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    s = settings
    samples = run(settings, turbines[:1], 24 * 2)

    def at_hour(hour: int) -> float:
        return fmean(
            x["ambient_temp_c"]
            for x in samples
            if datetime.fromisoformat(x["timestamp"]).hour == hour
        )

    peak = int(s.sim_ambient_temp_peak_hour_utc)
    assert at_hour(peak) == pytest.approx(
        s.sim_ambient_temp_mean_c + s.sim_ambient_temp_diurnal_c, abs=0.3
    )
    assert at_hour((peak + 12) % 24) == pytest.approx(
        s.sim_ambient_temp_mean_c - s.sim_ambient_temp_diurnal_c, abs=0.3
    )

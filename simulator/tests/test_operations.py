"""Operating events and component temperatures (SPEC §7, M11)."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from statistics import fmean
from typing import Any

from windsim.config import SimSettings
from windsim.model import ParkModel
from windsim.seed import TurbineSpec

START = datetime(2026, 10, 26, tzinfo=UTC)
BASE_FIELDS = ("wind_speed_ms", "pitch_angle_deg", "yaw_error_deg")


def run(
    settings: SimSettings, turbines: list[TurbineSpec], hours: float, start_hour: float = 0
) -> list[list[dict[str, Any]]]:
    model = ParkModel(settings, turbines)
    model.begin(START)
    dt = settings.sim_sample_interval_s
    first = int(start_hour * 3600 / dt)
    rows = []
    for i in range(int((start_hour + hours) * 3600 / dt)):
        row = model.step(START + timedelta(seconds=dt * i))
        if i >= first:
            rows.append(row)
    return rows


def test_planned_maintenance_is_staggered_per_turbine(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    s = settings.model_copy(update={"sim_faults_per_day": 0.0})
    rows = run(s, turbines, 24 * 3)
    for index in range(len(turbines)):
        maintenance = [
            datetime.fromisoformat(r[index]["timestamp"])
            for r in rows
            if r[index]["status_flag"] == "MAINTENANCE"
        ]
        if index > 1:  # day 2 + index lies beyond the 3 simulated days
            assert not maintenance
            continue
        begin = START + timedelta(days=1 + index, hours=8)
        assert min(maintenance) == begin
        assert max(maintenance) < begin + timedelta(hours=4)
        assert all(
            r[index]["active_power_kw"] == 0 and r[index]["rotor_speed_rpm"] == 0
            for r in rows
            if r[index]["status_flag"] == "MAINTENANCE"
        )


def test_faults_happen_at_the_configured_rate_and_stop_the_turbine(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    s = settings.model_copy(update={"sim_maintenance_duration_h": 0.0, "sim_faults_per_day": 2.0})
    rows = run(s, turbines, 24 * 4)
    starts = 0
    fault_samples = 0
    for index in range(len(turbines)):
        flags = [r[index]["status_flag"] for r in rows]
        starts += sum(
            1
            for a, b in zip(["OPERATING", *flags], flags, strict=False)
            if b == "FAULT" and a != "FAULT"
        )
        fault_samples += flags.count("FAULT")
    expected = 2.0 * 4 * len(turbines)
    assert 0.5 * expected < starts < 1.6 * expected
    mean_minutes = fault_samples * s.sim_sample_interval_s / 60 / starts
    assert 45 < mean_minutes < 105  # uniform 30-120 min, means ~75
    faulted = [r[i] for r in rows for i in range(len(turbines)) if r[i]["status_flag"] == "FAULT"]
    assert all(x["active_power_kw"] == 0 and x["rotor_speed_rpm"] == 0 for x in faulted)


def test_events_do_not_change_wind_or_scenarios(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    quiet = settings.model_copy(
        update={"sim_faults_per_day": 0.0, "sim_maintenance_duration_h": 0.0}
    )
    a = run(settings, turbines, 40)  # T1 maintenance: hours 32-36
    b = run(quiet, turbines, 40)
    assert [[{k: x[k] for k in BASE_FIELDS} for x in r] for r in a] == [
        [{k: x[k] for k in BASE_FIELDS} for x in r] for r in b
    ]
    statuses = Counter(x["status_flag"] for r in a for x in r)
    assert statuses["MAINTENANCE"] > 0


def test_component_temperatures_follow_load_with_lag(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    s = settings.model_copy(update={"sim_faults_per_day": 0.0, "sim_maintenance_duration_h": 0.0})
    rows = run(s, turbines[1:2], 24)  # T2: no gearbox scenario
    samples = [r[0] for r in rows]
    for x in samples:
        assert x["ambient_temp_c"] < x["main_bearing_temp_c"] < x["gearbox_oil_temp_c"]
    gear = [x["gearbox_oil_temp_c"] for x in samples]
    steps = [abs(b - a) for a, b in pairwise(gear)]
    assert max(steps) < 2.0  # thermal lag, no jumps
    hot = [x for x in samples if x["active_power_kw"] > 1500]
    cold = [x for x in samples if x["active_power_kw"] < 200]
    if hot and cold:
        assert fmean(x["gearbox_oil_temp_c"] for x in hot) > fmean(
            x["gearbox_oil_temp_c"] for x in cold
        )


def test_t1_gearbox_oil_heats_up_over_the_ramp(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    s = settings.model_copy(update={"sim_faults_per_day": 0.0, "sim_maintenance_duration_h": 0.0})
    first = run(s, turbines[:2], 24)
    last = run(s, turbines[:2], 24, start_hour=24 * 7)

    def excess(rows: list[list[dict[str, Any]]]) -> float:
        return fmean(r[0]["gearbox_oil_temp_c"] - r[1]["gearbox_oil_temp_c"] for r in rows)

    assert excess(last) - excess(first) > 0.6 * s.sim_t1_gearbox_oil_extra_c

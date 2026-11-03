import itertools
import random
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from tests.conftest import SEED_DIR
from windsim.config import SimSettings
from windsim.malformed import KINDS, MalformedInjector, make_malformed
from windsim.model import ParkModel
from windsim.seed import TurbineSpec, load_turbines

T0 = datetime(2026, 10, 26, 0, 0, tzinfo=UTC)


def run_model(model: ParkModel, steps: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i in range(steps):
        out.extend(model.step(T0 + timedelta(seconds=10 * i)))
    return out


# --- seed / curve ----------------------------------------------------------


def test_curve_interpolates_and_is_constant_above_rated(turbines: list[TurbineSpec]) -> None:
    curve = turbines[0].curve

    assert curve.power_at(3.5) == pytest.approx(62.5)
    assert curve.power_at(12.0) == 2000.0
    assert curve.power_at(20.0) == 2000.0
    assert curve.rated_wind_ms == 12.0


def test_turbines_beyond_seed_are_healthy_copies_with_seed_ids() -> None:
    turbines = load_turbines(SEED_DIR, 6)

    assert [t.name for t in turbines] == ["T1", "T2", "T3", "T4", "T5", "T6"]
    assert str(turbines[5].id) == "00000000-0000-4000-8000-000000000006"


# --- healthy model ---------------------------------------------------------


def test_same_seed_gives_identical_data(settings: SimSettings, turbines: list[TurbineSpec]) -> None:
    assert run_model(ParkModel(settings, turbines), 200) == run_model(
        ParkModel(settings, turbines), 200
    )


def test_other_seed_gives_other_data(settings: SimSettings, turbines: list[TurbineSpec]) -> None:
    other = settings.model_copy(update={"sim_seed": 7})

    assert run_model(ParkModel(settings, turbines), 50) != run_model(ParkModel(other, turbines), 50)


def test_one_day_of_healthy_samples_stays_within_validation_ranges(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    samples = run_model(ParkModel(settings, turbines), 8640)

    assert len(samples) == 4 * 8640
    for s in samples:
        assert 0 <= s["wind_speed_ms"] <= 60
        assert -50 <= s["active_power_kw"] <= 1.2 * 2000
        assert -5 <= s["pitch_angle_deg"] <= 95
        assert -40 <= s["generator_temp_c"] <= 200
        assert -180 <= s["yaw_error_deg"] <= 180
        assert s["status_flag"] in {"OPERATING", "STOPPED"}
        assert datetime.fromisoformat(s["timestamp"]).tzinfo is not None


def test_healthy_power_follows_the_curve_on_average(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    # healthy T1 only, without gusts: the fault scenarios would bias the ratio
    healthy = settings.model_copy(update={"sim_gusts_per_day": 0.0})
    samples = run_model(ParkModel(healthy, turbines[:1]), 8640)
    curve = turbines[0].curve
    ratios = [
        s["active_power_kw"] / curve.power_at(s["wind_speed_ms"])
        for s in samples
        if 5 <= s["wind_speed_ms"] <= 11
    ]

    assert sum(ratios) / len(ratios) == pytest.approx(1.0, abs=0.01)


def test_wind_is_temporally_correlated(settings: SimSettings, turbines: list[TurbineSpec]) -> None:
    winds = [s["wind_speed_ms"] for s in run_model(ParkModel(settings, turbines[:1]), 2000)]
    steps = [abs(b - a) for a, b in itertools.pairwise(winds)]

    assert max(steps) < 1.0  # no white noise jumps between 10-s samples


def test_storm_stops_turbine_with_hysteresis(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    calm = {"sim_wind_std_ms": 0.0, "sim_wind_turbine_std_ms": 0.0}
    calm |= {"sim_wind_diurnal_amplitude_ms": 0.0}
    model = ParkModel(settings.model_copy(update={**calm, "sim_wind_mean_ms": 27.0}), turbines[:1])

    [storm] = model.step(T0)
    model.settings = settings.model_copy(update={**calm, "sim_wind_mean_ms": 22.0})
    [still_stopped] = model.step(T0 + timedelta(seconds=10))
    model.settings = settings.model_copy(update={**calm, "sim_wind_mean_ms": 19.0})
    [restarted] = model.step(T0 + timedelta(seconds=20))

    assert (storm["status_flag"], storm["active_power_kw"]) == ("STOPPED", 0.0)
    assert (still_stopped["status_flag"], still_stopped["active_power_kw"]) == ("STOPPED", 0.0)
    assert restarted["status_flag"] == "OPERATING"
    assert restarted["active_power_kw"] > 1500


def test_below_cut_in_power_is_zero(settings: SimSettings, turbines: list[TurbineSpec]) -> None:
    calm = {"sim_wind_std_ms": 0.0, "sim_wind_turbine_std_ms": 0.0}
    calm |= {"sim_wind_diurnal_amplitude_ms": 0.0, "sim_wind_mean_ms": 2.0}
    [sample] = ParkModel(settings.model_copy(update=calm), turbines[:1]).step(T0)

    assert sample["active_power_kw"] == 0.0


# --- malformed -------------------------------------------------------------

VALID = {
    "turbine_id": "00000000-0000-4000-8000-000000000001",
    "timestamp": T0.isoformat(),
    "wind_speed_ms": 8.0,
}


def test_negative_wind() -> None:
    assert make_malformed(VALID, "negative_wind", random.Random(1))["wind_speed_ms"] < 0


def test_missing_timestamp() -> None:
    assert "timestamp" not in make_malformed(VALID, "missing_timestamp", random.Random(1))


def test_unknown_turbine() -> None:
    bad = make_malformed(VALID, "unknown_turbine", random.Random(1))

    assert bad["turbine_id"] != VALID["turbine_id"]


def test_malformed_does_not_modify_the_original() -> None:
    original = dict(VALID)
    for kind in KINDS:
        make_malformed(VALID, kind, random.Random(1))

    assert original == VALID


@pytest.mark.parametrize(("rate", "expected"), [(0.0, 0), (1.0, 100)])
def test_injector_rate_extremes(rate: float, expected: int) -> None:
    injector = MalformedInjector(rate, seed=1)

    assert len(injector.extra_messages([VALID] * 100)) == expected
    assert sum(injector.counts.values()) == expected


def test_injector_rate_is_roughly_respected() -> None:
    injector = MalformedInjector(0.02, seed=1)

    count = len(injector.extra_messages([VALID] * 50_000))

    assert 800 <= count <= 1200
    assert all(n > 0 for n in injector.counts.values())

"""Turbines created via the API are adopted by the simulator (SPEC §7, M9)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from windsim.catalog import TurbineCatalog, is_seed_id, spec_from_api
from windsim.config import SimSettings
from windsim.model import ParkModel
from windsim.seed import TurbineSpec

A = uuid.UUID("6f1c2d0e-8a4b-4c3d-9e2f-1a2b3c4d5e6f")
B = uuid.UUID("7a1c2d0e-8a4b-4c3d-9e2f-1a2b3c4d5e6f")
T1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
T0 = datetime(2026, 10, 26, tzinfo=UTC)


def detail(turbine_id: uuid.UUID = A, **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": str(turbine_id),
        "name": "Neu",
        "location": "Testpark",
        "cut_in_speed_ms": 3.5,
        "cut_out_speed_ms": 24.0,
        "rated_power_kw": 3000.0,
        "power_curve": [
            {"wind_speed_ms": 0.0, "power_kw": 0.0},
            {"wind_speed_ms": 4.0, "power_kw": 150.0},
            {"wind_speed_ms": 13.0, "power_kw": 3000.0},
        ],
    }
    data.update(overrides)
    return data


def test_spec_from_api() -> None:
    spec = spec_from_api(detail())

    assert spec.id == A
    assert (spec.cut_in_speed_ms, spec.cut_out_speed_ms, spec.rated_power_kw) == (3.5, 24.0, 3000.0)
    assert spec.curve.power_at(8.5) == pytest.approx(1575.0)
    assert spec.curve.rated_wind_ms == 13.0


def test_seed_ids_are_recognised() -> None:
    assert is_seed_id(T1)
    assert is_seed_id(uuid.UUID("00000000-0000-4000-8000-000000000012"))
    assert not is_seed_id(A)


def test_first_poll_adopts_everything_except_seed_turbines() -> None:
    catalog = TurbineCatalog(known={T1})

    assert catalog.poll([T1, A, B]) == [A, B]
    assert catalog.poll([T1, A, B]) == []


def test_seed_ids_from_the_api_are_ignored_even_beyond_the_turbine_count() -> None:
    # SIM_TURBINE_COUNT=2: T3/T4 exist in the DB but stay without data, as before M9
    t3 = uuid.UUID("00000000-0000-4000-8000-000000000003")
    catalog = TurbineCatalog(known={T1})

    assert catalog.poll([T1, t3]) == []
    assert catalog.poll([T1, t3]) == []


def test_later_turbines_are_adopted_on_the_second_sighting() -> None:
    """Gives the ingestion registry one refresh interval to learn the new id."""
    catalog = TurbineCatalog(known=set())
    assert catalog.poll([]) == []

    assert catalog.poll([A]) == []
    assert catalog.poll([A, B]) == [A]
    assert catalog.poll([A, B]) == [B]
    assert catalog.poll([A, B]) == []


def test_turbine_that_disappears_again_is_not_adopted() -> None:
    catalog = TurbineCatalog(known=set())
    catalog.poll([])

    assert catalog.poll([A]) == []
    assert catalog.poll([]) == []
    assert catalog.poll([A]) == []


def test_failed_adoption_is_retried() -> None:
    catalog = TurbineCatalog(known=set())

    assert catalog.poll([A]) == [A]
    catalog.forget(A)  # detail request failed
    assert catalog.poll([A]) == [A]


def test_added_turbine_is_healthy_and_uses_its_own_curve(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    # Index 1 would be T2 (yaw scenario); an adopted turbine must never get a scenario
    model = ParkModel(settings, turbines[:1])
    model.begin(T0)
    model.add_turbine(spec_from_api(detail()))
    late = T0 + timedelta(days=7)  # yaw (T2) and pitch (T4) scenarios active by now

    samples = [s for i in range(360) for s in model.step(late + timedelta(seconds=10 * i))]
    new = [s for s in samples if s["turbine_id"] == str(A)]

    assert len(new) == 360
    assert max(abs(s["yaw_error_deg"]) for s in new) < 10  # noise only, no 20° offset
    assert max(s["active_power_kw"] for s in new) <= 3000.0 * 1.1
    assert {s["turbine_id"] for s in samples} == {str(turbines[0].id), str(A)}


def test_adding_a_known_turbine_twice_is_ignored(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    model = ParkModel(settings, turbines[:1])
    model.add_turbine(spec_from_api(detail()))
    model.add_turbine(spec_from_api(detail()))
    model.begin(T0)

    assert len(model.step(T0)) == 2

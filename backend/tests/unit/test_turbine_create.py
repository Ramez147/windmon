"""Validation of turbines created via the API (SPEC §3/§6, M9). Same rules as the seed."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.turbines import TurbineCreate, TurbinePosition

CURVE = [
    {"wind_speed_ms": 0, "power_kw": 0},
    {"wind_speed_ms": 3, "power_kw": 25},
    {"wind_speed_ms": 12, "power_kw": 2000},
]


def payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name": "T9",
        "location": "Demo-Windpark (simuliert), Standort 9",
        "cut_in_speed_ms": 3.0,
        "cut_out_speed_ms": 25.0,
        "rated_power_kw": 2000.0,
        "power_curve": CURVE,
    }
    data.update(overrides)
    return data


def test_valid_turbine() -> None:
    turbine = TurbineCreate.model_validate(payload())
    assert turbine.name == "T9"
    assert [p.power_kw for p in turbine.power_curve] == [0, 25, 2000]


def test_name_and_location_are_stripped() -> None:
    turbine = TurbineCreate.model_validate(payload(name="  T9 ", location=" Feld 3 "))
    assert (turbine.name, turbine.location) == ("T9", "Feld 3")


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 101},
        {"location": ""},
        {"location": "x" * 201},
        {"cut_in_speed_ms": -1},
        {"cut_in_speed_ms": 25.0},  # not below cut-out
        {"cut_out_speed_ms": 0},
        {"rated_power_kw": 0},
        {"rated_power_kw": float("nan")},
        {"power_curve": CURVE[:1]},  # fewer than 2 points
        {"power_curve": [CURVE[0], CURVE[2], CURVE[1]]},  # not increasing
        {"power_curve": [*CURVE, {"wind_speed_ms": 12, "power_kw": 2000}]},  # duplicate speed
        {"power_curve": [{"wind_speed_ms": -1, "power_kw": 0}, CURVE[2]]},
        {"power_curve": [CURVE[0], {"wind_speed_ms": 3, "power_kw": -5}, CURVE[2]]},
        {"rated_power_kw": 3000.0},  # curve does not end at rated power
        {
            "power_curve": [
                CURVE[0],
                {"wind_speed_ms": 10, "power_kw": 2100},  # peak above rated power
                CURVE[2],
            ]
        },
        {"id": "00000000-0000-4000-8000-000000000009"},  # id is assigned by the server
        {"latitude": 54.0},  # coordinates only together (M12)
        {"longitude": 8.9},
        {"latitude": -90.5, "longitude": 8.9},
        {"latitude": 54.0, "longitude": 181.0},
        {"latitude": float("nan"), "longitude": 8.9},
    ],
)
def test_invalid_turbine_is_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        TurbineCreate.model_validate(payload(**overrides))


def test_curve_error_names_the_rule() -> None:
    with pytest.raises(ValidationError, match="rated power"):
        TurbineCreate.model_validate(payload(rated_power_kw=3000.0))


def test_coordinates_are_optional_and_accepted() -> None:
    assert TurbineCreate.model_validate(payload()).latitude is None
    turbine = TurbineCreate.model_validate(payload(latitude=54.0512, longitude=8.9569))
    assert (turbine.latitude, turbine.longitude) == (54.0512, 8.9569)


def test_position_needs_both_values_in_range() -> None:
    position = TurbinePosition.model_validate({"latitude": 54.0262, "longitude": 8.8876})
    assert (position.latitude, position.longitude) == (54.0262, 8.8876)
    cleared = TurbinePosition.model_validate({"latitude": None, "longitude": None})
    assert (cleared.latitude, cleared.longitude) == (None, None)
    for bad in (
        {"latitude": 54.0},
        {"latitude": 54.0, "longitude": None},
        {"latitude": 91.0, "longitude": 8.0},
        {"latitude": 54.0, "longitude": -181.0},
        {"latitude": 54.0, "longitude": 8.0, "name": "x"},
    ):
        with pytest.raises(ValidationError):
            TurbinePosition.model_validate(bad)

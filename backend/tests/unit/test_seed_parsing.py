import json
import os
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.seed.parsing import (
    CurvePoint,
    SeedError,
    TurbineSeed,
    check_curve_matches_turbine,
    extend_turbines,
    parse_power_curve,
    parse_turbines,
)

VALID_CURVE = """# comment line
wind_speed_ms,power_kw
0,0
3,25
12,2000
"""


def turbine_dict(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": "00000000-0000-4000-8000-000000000001",
        "name": "T1",
        "location": "Somewhere",
        "cut_in_speed_ms": 3.0,
        "cut_out_speed_ms": 25.0,
        "rated_power_kw": 2000.0,
        "power_curve": "curve.csv",
    }
    data.update(overrides)
    return data


def turbines_json(*turbines: dict[str, Any]) -> str:
    return json.dumps({"_comment": "x", "turbines": list(turbines)})


# --- power curve -----------------------------------------------------------


def test_parse_power_curve_skips_comments_and_reads_points() -> None:
    points = parse_power_curve(VALID_CURVE)

    assert points == [
        CurvePoint(wind_speed_ms=0.0, power_kw=0.0),
        CurvePoint(wind_speed_ms=3.0, power_kw=25.0),
        CurvePoint(wind_speed_ms=12.0, power_kw=2000.0),
    ]


def test_parse_power_curve_rejects_wrong_header() -> None:
    with pytest.raises(SeedError, match="header"):
        parse_power_curve("wind,power\n0,0\n12,2000\n")


def test_parse_power_curve_requires_strictly_increasing_wind() -> None:
    with pytest.raises(SeedError, match="increasing"):
        parse_power_curve("wind_speed_ms,power_kw\n0,0\n5,100\n5,200\n")


def test_parse_power_curve_rejects_negative_power() -> None:
    with pytest.raises(SeedError):
        parse_power_curve("wind_speed_ms,power_kw\n0,-1\n12,2000\n")


def test_parse_power_curve_rejects_non_numeric_value() -> None:
    with pytest.raises(SeedError):
        parse_power_curve("wind_speed_ms,power_kw\n0,abc\n12,2000\n")


def test_parse_power_curve_needs_at_least_two_points() -> None:
    with pytest.raises(SeedError, match="at least 2"):
        parse_power_curve("wind_speed_ms,power_kw\n12,2000\n")


# --- turbines --------------------------------------------------------------


def test_parse_turbines_reads_all_fields() -> None:
    [turbine] = parse_turbines(turbines_json(turbine_dict()))

    assert turbine == TurbineSeed(
        id=uuid.UUID("00000000-0000-4000-8000-000000000001"),
        name="T1",
        location="Somewhere",
        cut_in_speed_ms=3.0,
        cut_out_speed_ms=25.0,
        rated_power_kw=2000.0,
        power_curve="curve.csv",
    )


def test_parse_turbines_rejects_unknown_fields() -> None:
    with pytest.raises(SeedError):
        parse_turbines(turbines_json(turbine_dict(colour="red")))


def test_parse_turbines_rejects_duplicate_ids() -> None:
    with pytest.raises(SeedError, match="duplicate"):
        parse_turbines(turbines_json(turbine_dict(), turbine_dict(name="T2")))


def test_parse_turbines_rejects_duplicate_names() -> None:
    other_id = "00000000-0000-4000-8000-000000000002"
    with pytest.raises(SeedError, match="duplicate"):
        parse_turbines(turbines_json(turbine_dict(), turbine_dict(id=other_id)))


def test_parse_turbines_requires_cut_in_below_cut_out() -> None:
    with pytest.raises(SeedError):
        parse_turbines(turbines_json(turbine_dict(cut_in_speed_ms=30.0)))


def test_parse_turbines_requires_positive_rated_power() -> None:
    with pytest.raises(SeedError):
        parse_turbines(turbines_json(turbine_dict(rated_power_kw=0)))


# --- consistency -----------------------------------------------------------


def test_curve_must_end_at_rated_power() -> None:
    [turbine] = parse_turbines(turbines_json(turbine_dict(rated_power_kw=3000.0)))

    with pytest.raises(SeedError, match="rated"):
        check_curve_matches_turbine(parse_power_curve(VALID_CURVE), turbine)


def test_curve_matching_rated_power_is_accepted() -> None:
    [turbine] = parse_turbines(turbines_json(turbine_dict()))

    check_curve_matches_turbine(parse_power_curve(VALID_CURVE), turbine)


# --- shipped seed files ----------------------------------------------------

SEED_DIR = Path(os.environ.get("SEED_DIR", Path(__file__).resolve().parents[3] / "db" / "seed"))


@pytest.mark.skipif(not SEED_DIR.is_dir(), reason="seed directory not available")
def test_shipped_seed_files_are_consistent() -> None:
    turbines = parse_turbines((SEED_DIR / "turbines.json").read_text(encoding="utf-8"))

    assert [t.name for t in turbines] == ["T1", "T2", "T3", "T4"]
    for turbine in turbines:
        curve = parse_power_curve((SEED_DIR / turbine.power_curve).read_text(encoding="utf-8"))
        check_curve_matches_turbine(curve, turbine)


def test_extend_turbines_adds_healthy_copies_with_seed_ids() -> None:
    [first] = parse_turbines(turbines_json(turbine_dict()))

    extended = extend_turbines([first], 3)

    assert [t.name for t in extended] == ["T1", "T2", "T3"]
    assert extended[2].id == uuid.UUID("00000000-0000-4000-8000-000000000003")
    assert extended[2].rated_power_kw == first.rated_power_kw
    assert extend_turbines([first], 1) == [first]


# --- coordinates (M12) -------------------------------------------------------


def test_parse_turbines_reads_coordinates() -> None:
    [turbine] = parse_turbines(turbines_json(turbine_dict(latitude=54.05, longitude=8.95)))
    assert (turbine.latitude, turbine.longitude) == (54.05, 8.95)


def test_coordinates_are_optional() -> None:
    [turbine] = parse_turbines(turbines_json(turbine_dict()))
    assert (turbine.latitude, turbine.longitude) == (None, None)


@pytest.mark.parametrize(
    "coordinates",
    [
        {"latitude": 54.0},  # only one of both
        {"longitude": 8.9},
        {"latitude": 90.1, "longitude": 8.9},
        {"latitude": 54.0, "longitude": -180.1},
    ],
)
def test_invalid_coordinates_are_rejected(coordinates: dict[str, float]) -> None:
    with pytest.raises(SeedError):
        parse_turbines(turbines_json(turbine_dict(**coordinates)))


def test_shipped_seed_turbines_have_coordinates() -> None:
    turbines = parse_turbines((SEED_DIR / "turbines.json").read_text(encoding="utf-8"))
    assert all(t.latitude is not None and t.longitude is not None for t in turbines)


def test_extend_turbines_continues_the_row_eastwards() -> None:
    first = parse_turbines(turbines_json(turbine_dict(latitude=54.05, longitude=8.95)))
    extended = extend_turbines(first, 3)
    assert [t.latitude for t in extended] == [54.05, 54.05, 54.05]
    longitudes = [t.longitude for t in extended]
    assert longitudes[0] is not None and longitudes[1] is not None and longitudes[2] is not None
    assert 0 < longitudes[1] - longitudes[0] == pytest.approx(longitudes[2] - longitudes[1])


def test_extend_turbines_without_coordinates_stays_without() -> None:
    [first] = parse_turbines(turbines_json(turbine_dict()))
    assert extend_turbines([first], 2)[1].latitude is None

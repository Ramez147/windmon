"""`/park/daily` and the M10 telemetry fields against the test database.

Uses its own turbine (created via the API, unique name) and bins in 2034, so other
modules' data in the shared session database does not interfere.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert

from app.api.main import create_app
from app.core.config import Settings
from app.models import TelemetryData
from tests.integration.test_ingestion import amqp_settings  # noqa: F401

pytestmark = pytest.mark.integration

DAY0 = datetime(2034, 3, 1, tzinfo=UTC)
STEP = timedelta(minutes=10)


@pytest.fixture
def client(amqp_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    with TestClient(create_app(amqp_settings)) as test_client:
        yield test_client


@pytest.fixture
def turbine(client: TestClient, engine: Engine) -> str:
    """Rated 1800 kW, expected 900 kW at 7.5 m/s; 3 bins on day 0, 1 bin on day 1."""
    body = {
        "name": f"P-{uuid.uuid4().hex[:8]}",
        "location": "Parktest",
        "cut_in_speed_ms": 3.0,
        "cut_out_speed_ms": 25.0,
        "rated_power_kw": 1800.0,
        "power_curve": [
            {"wind_speed_ms": 0.0, "power_kw": 0.0},
            {"wind_speed_ms": 3.0, "power_kw": 0.0},
            {"wind_speed_ms": 12.0, "power_kw": 1800.0},
        ],
    }
    turbine_id: str = client.post("/api/v1/turbines", json=body).json()["id"]

    def row(ts: datetime, **overrides: Any) -> dict[str, Any]:
        data: dict[str, Any] = {
            "turbine_id": uuid.UUID(turbine_id),
            "timestamp": ts,
            "wind_speed_ms": 7.5,
            "active_power_kw": 720.0,
            "pitch_angle_deg": 0.0,
            "generator_temp_c": 55.0,
            "yaw_error_deg": 1.0,
            "status_flag": "OPERATING",
            "sample_count": 60,
            "is_valid": True,
            "filter_reason": None,
            "deviation_pct": 20.0,
            "wind_direction_deg": 245.0,
            "rotor_speed_rpm": 10.0,
            "ambient_temp_c": 8.5,
        }
        data.update(overrides)
        return data

    with engine.begin() as c:
        c.execute(
            insert(TelemetryData),
            [
                row(DAY0),
                row(DAY0 + STEP, deviation_pct=10.0),
                row(
                    DAY0 + 2 * STEP,
                    wind_speed_ms=27.0,
                    active_power_kw=0.0,
                    status_flag="STOPPED",
                    is_valid=False,
                    filter_reason="storm",
                    deviation_pct=None,
                    rotor_speed_rpm=0.0,
                ),
                row(DAY0 + timedelta(days=1), wind_direction_deg=None, rotor_speed_rpm=None),
            ],
        )
    return turbine_id


def test_telemetry_returns_the_new_quantities(client: TestClient, turbine: str) -> None:
    items = client.get(f"/api/v1/turbines/{turbine}/telemetry").json()["items"]

    assert items[0]["wind_direction_deg"] == 245.0
    assert items[0]["rotor_speed_rpm"] == 10.0
    assert items[0]["ambient_temp_c"] == 8.5
    assert items[-1]["rotor_speed_rpm"] is None


def test_park_daily_per_turbine_and_day(client: TestClient, turbine: str) -> None:
    params = {"from": DAY0.isoformat(), "to": (DAY0 + timedelta(days=2)).isoformat()}
    body = client.get("/api/v1/park/daily", params=params).json()

    assert body["start"].startswith("2034-03-01T00:00:00")
    assert body["end"].startswith("2034-03-03T00:00:00")
    by_id = {t["turbine_id"]: t for t in body["turbines"]}
    entry = by_id[turbine]
    assert entry["rated_power_kw"] == 1800.0
    day0, day1 = entry["days"]
    assert day0["day"] == "2034-03-01"
    assert (day0["bins"], day0["operating_bins"], day0["valid_bins"]) == (3, 2, 2)
    assert day0["availability_pct"] == pytest.approx(200 / 3)
    assert day0["energy_kwh"] == pytest.approx(1440 / 6)
    assert day0["expected_kwh"] == pytest.approx(1800 / 6)
    assert day0["lost_kwh"] == pytest.approx(360 / 6)
    assert day0["mean_deviation_pct"] == pytest.approx(15.0)
    assert day1["day"] == "2034-03-02"
    assert day1["bins"] == 1

    # seeded turbines are listed too, without bins in this range
    t1 = by_id["00000000-0000-4000-8000-000000000001"]
    assert t1["name"] == "T1"
    assert t1["days"] == []


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2034-03-01T00:00:00+00:00", "to": "2034-05-01T00:00:00+00:00"},  # > 31 days
        {"from": "2034-03-02T00:00:00+00:00", "to": "2034-03-01T00:00:00+00:00"},  # reversed
        {"from": "2034-03-01T00:00:00"},  # naive
    ],
)
def test_park_daily_rejects_bad_ranges(client: TestClient, params: dict[str, str]) -> None:
    assert client.get("/api/v1/park/daily", params=params).status_code == 422


def test_park_daily_default_range(client: TestClient) -> None:
    body = client.get("/api/v1/park/daily").json()

    start = datetime.fromisoformat(body["start"])
    end = datetime.fromisoformat(body["end"])
    assert end - start == timedelta(days=8)
    assert abs(datetime.now(UTC) - end) < timedelta(minutes=1)

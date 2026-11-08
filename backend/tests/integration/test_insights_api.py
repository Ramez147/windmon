"""`/turbines/{id}/insights` and the M11 telemetry fields against the test database.

Own turbine (unique name) with bins in 2035, so other modules' data does not interfere.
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

DAY0 = datetime(2035, 5, 1, tzinfo=UTC)
STEP = timedelta(minutes=10)
H = 1 / 6


@pytest.fixture
def client(amqp_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    with TestClient(create_app(amqp_settings)) as test_client:
        yield test_client


@pytest.fixture
def turbine(client: TestClient, engine: Engine) -> str:
    """Rated 1800 kW, 900 kW expected at 7.5 m/s: full, partial, fault, maintenance bins."""
    body = {
        "name": f"I-{uuid.uuid4().hex[:8]}",
        "location": "Cockpittest",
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
            "active_power_kw": 900.0,
            "pitch_angle_deg": 0.0,
            "generator_temp_c": 55.0,
            "yaw_error_deg": 1.0,
            "status_flag": "OPERATING",
            "sample_count": 60,
            "is_valid": True,
            "filter_reason": None,
            "deviation_pct": 0.0,
            "rotor_speed_rpm": 10.0,
            "ambient_temp_c": 8.5,
            "main_bearing_temp_c": 35.0,
            "gearbox_oil_temp_c": 60.0,
        }
        data.update(overrides)
        return data

    with engine.begin() as c:
        c.execute(
            insert(TelemetryData),
            [
                row(DAY0),
                row(DAY0 + STEP, active_power_kw=720.0, deviation_pct=20.0),
                row(
                    DAY0 + 2 * STEP,
                    active_power_kw=0.0,
                    status_flag="FAULT",
                    is_valid=False,
                    filter_reason="fault",
                    deviation_pct=None,
                ),
                row(
                    DAY0 + 3 * STEP,
                    active_power_kw=0.0,
                    status_flag="MAINTENANCE",
                    is_valid=False,
                    filter_reason="status",
                    deviation_pct=None,
                    gearbox_oil_temp_c=72.5,
                ),
            ],
        )
    return turbine_id


def params(days: int = 2) -> dict[str, str]:
    return {"from": DAY0.isoformat(), "to": (DAY0 + timedelta(days=days)).isoformat()}


def test_telemetry_returns_component_temperatures(client: TestClient, turbine: str) -> None:
    items = client.get(f"/api/v1/turbines/{turbine}/telemetry").json()["items"]
    assert items[0]["main_bearing_temp_c"] == 35.0
    assert items[-1]["gearbox_oil_temp_c"] == 72.5


def test_insights(client: TestClient, turbine: str) -> None:
    body = client.get(f"/api/v1/turbines/{turbine}/insights", params=params()).json()

    assert body["rated_power_kw"] == 1800.0
    assert body["latest"]["status_flag"] == "MAINTENANCE"
    assert body["energy_kwh"] == pytest.approx(1620 * H)
    assert body["availability_pct"] == pytest.approx(50.0)
    hours = {c["category"]: c["hours"] for c in body["time_categories"]}
    assert hours == pytest.approx(
        {
            "full_performance": H,
            "partial_performance": H,
            "forced_outage": H,
            "planned_maintenance": H,
        }
    )
    losses = [(x["cause"], x["kwh"]) for x in body["losses"]]
    assert losses[0][0] in {"forced_outage", "planned_maintenance"}
    assert losses[-1] == ("underperformance", pytest.approx(180 * H))
    assert body["daily"][0]["gearbox_oil_max_c"] == 72.5
    assert body["heatmap"][0]["share_pct"] == pytest.approx(50.0)
    components = {c["component"]: c["status"] for c in body["components"]}
    assert components["gearbox"] == "warning"
    assert components["main_bearing"] == "ok"
    assert body["limits"]["gearbox_oil_warn_c"] == 70.0


def test_insights_unknown_turbine_is_404(client: TestClient) -> None:
    response = client.get(f"/api/v1/turbines/{uuid.uuid4()}/insights", params=params())
    assert response.status_code == 404


def test_insights_rejects_too_long_ranges(client: TestClient, turbine: str) -> None:
    response = client.get(f"/api/v1/turbines/{turbine}/insights", params=params(40))
    assert response.status_code == 422

"""Creating turbines via the API (SPEC §6, M9) against the test database.

Created turbines stay in the session database, so every test uses a unique name.
"""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.core.config import Settings
from tests.integration.test_ingestion import amqp_settings  # noqa: F401

pytestmark = pytest.mark.integration

CURVE = [
    {"wind_speed_ms": 0.0, "power_kw": 0.0},
    {"wind_speed_ms": 4.0, "power_kw": 150.0},
    {"wind_speed_ms": 13.0, "power_kw": 3000.0},
]


@pytest.fixture
def client(amqp_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    with TestClient(create_app(amqp_settings)) as test_client:
        yield test_client


def payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name": f"N-{uuid.uuid4().hex[:8]}",
        "location": "Testpark, Standort 1",
        "cut_in_speed_ms": 3.5,
        "cut_out_speed_ms": 24.0,
        "rated_power_kw": 3000.0,
        "power_curve": CURVE,
    }
    data.update(overrides)
    return data


def test_create_turbine_and_read_it_back(client: TestClient) -> None:
    body = payload()
    response = client.post("/api/v1/turbines", json=body)

    assert response.status_code == 201
    created = response.json()
    turbine_id = created["id"]
    assert uuid.UUID(turbine_id).version == 4
    assert {k: created[k] for k in body} == body

    assert client.get(f"/api/v1/turbines/{turbine_id}").json() == created

    listed = {t["id"]: t for t in client.get("/api/v1/turbines").json()["items"]}
    assert listed[turbine_id]["name"] == body["name"]
    assert listed[turbine_id]["traffic_light"] == "grey"  # no data yet
    assert listed[turbine_id]["open_event"] is None

    curve = client.get(f"/api/v1/turbines/{turbine_id}/power-curve").json()
    assert curve["rated_power_kw"] == 3000.0
    assert curve["reference"] == CURVE
    assert curve["points"] == []


def test_seeded_turbine_detail(client: TestClient) -> None:
    t1 = "00000000-0000-4000-8000-000000000001"
    body = client.get(f"/api/v1/turbines/{t1}").json()
    assert body["name"] == "T1"
    assert body["latitude"] is not None and body["longitude"] is not None  # seed (M12)
    assert body["power_curve"][-1]["power_kw"] == body["rated_power_kw"]


def test_duplicate_name_is_a_conflict(client: TestClient) -> None:
    body = payload()
    assert client.post("/api/v1/turbines", json=body).status_code == 201

    response = client.post("/api/v1/turbines", json={**body, "name": f" {body['name']} "})
    assert response.status_code == 409
    assert body["name"] in response.json()["detail"]

    assert client.post("/api/v1/turbines", json={**body, "name": "T1"}).status_code == 409


@pytest.mark.parametrize(
    "overrides",
    [{"rated_power_kw": 2500.0}, {"cut_in_speed_ms": 30.0}, {"power_curve": CURVE[:1]}],
)
def test_invalid_turbine_is_rejected_and_not_stored(
    client: TestClient, overrides: dict[str, Any]
) -> None:
    body = payload(**overrides)
    assert client.post("/api/v1/turbines", json=body).status_code == 422

    names = {t["name"] for t in client.get("/api/v1/turbines").json()["items"]}
    assert body["name"] not in names


def test_unknown_turbine_detail_is_404(client: TestClient) -> None:
    unknown = "00000000-0000-4000-8000-0000000000ff"
    assert client.get(f"/api/v1/turbines/{unknown}").status_code == 404


def test_coordinates_are_stored_and_listed(client: TestClient) -> None:
    body = payload(latitude=54.0601, longitude=8.9822)
    created = client.post("/api/v1/turbines", json=body).json()
    assert (created["latitude"], created["longitude"]) == (54.0601, 8.9822)
    listed = {t["id"]: t for t in client.get("/api/v1/turbines").json()["items"]}
    assert listed[created["id"]]["latitude"] == 54.0601

    without = client.post("/api/v1/turbines", json=payload()).json()
    assert (without["latitude"], without["longitude"]) == (None, None)


def test_position_can_be_set_and_removed(client: TestClient) -> None:
    created = client.post("/api/v1/turbines", json=payload()).json()
    url = f"/api/v1/turbines/{created['id']}/position"

    moved = client.put(url, json={"latitude": 54.0262, "longitude": 8.8876})
    assert moved.status_code == 200
    assert (moved.json()["latitude"], moved.json()["longitude"]) == (54.0262, 8.8876)
    listed = {t["id"]: t for t in client.get("/api/v1/turbines").json()["items"]}
    assert listed[created["id"]]["longitude"] == 8.8876

    cleared = client.put(url, json={"latitude": None, "longitude": None}).json()
    assert (cleared["latitude"], cleared["longitude"]) == (None, None)

    assert client.put(url, json={"latitude": 54.0}).status_code == 422
    unknown = "00000000-0000-4000-8000-0000000000ff"
    position = {"latitude": 54.0, "longitude": 8.0}
    assert client.put(f"/api/v1/turbines/{unknown}/position", json=position).status_code == 404

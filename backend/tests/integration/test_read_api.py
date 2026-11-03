"""Read API against the test database (SPEC §6). T2 is reserved for this module."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, insert

from app.api.main import create_app
from app.core.config import Settings
from app.models import DiagnosticLog, RawTelemetry, TelemetryData, UnderperformanceEvent
from tests.integration.test_ingestion import amqp_settings  # noqa: F401

pytestmark = pytest.mark.integration

T2 = uuid.UUID("00000000-0000-4000-8000-000000000002")
UNKNOWN = uuid.UUID("00000000-0000-4000-8000-0000000000ff")
BIN0 = datetime(2035, 1, 1, tzinfo=UTC)
STEP = timedelta(minutes=10)


@pytest.fixture
def data(engine: Engine) -> Iterator[dict[str, Any]]:
    """Five T2 bins (one storm-filtered), one open medium event with two diagnoses,
    and a raw sample "now" so the turbine counts as live."""

    def wipe() -> None:
        with engine.begin() as c:
            c.execute(delete(UnderperformanceEvent).where(UnderperformanceEvent.turbine_id == T2))
            c.execute(delete(TelemetryData).where(TelemetryData.turbine_id == T2))
            c.execute(delete(RawTelemetry).where(RawTelemetry.turbine_id == T2))

    wipe()
    now = datetime.now(UTC).replace(microsecond=0)
    bins = [
        {
            "turbine_id": T2,
            "timestamp": BIN0 + i * STEP,
            "wind_speed_ms": 27.0 if i == 2 else 8.0,
            "active_power_kw": 0.0 if i == 2 else 750.0,
            "pitch_angle_deg": 0.0,
            "generator_temp_c": 60.0,
            "yaw_error_deg": 20.0,
            "status_flag": "STOPPED" if i == 2 else "OPERATING",
            "sample_count": 60,
            "is_valid": i != 2,
            "filter_reason": "storm" if i == 2 else None,
            "deviation_pct": None if i == 2 else 17.6,
            "analyzed_at": now,
        }
        for i in range(5)
    ]
    with engine.begin() as c:
        c.execute(insert(TelemetryData), bins)
        event_id = c.execute(
            insert(UnderperformanceEvent)
            .values(
                turbine_id=T2,
                start_time=BIN0,
                deviation_pct=21.7,
                severity="medium",
                status="open",
                reopen_count=2,
            )
            .returning(UnderperformanceEvent.id)
        ).scalar_one()
        c.execute(
            insert(DiagnosticLog),
            [
                {
                    "event_id": event_id,
                    "root_cause": "B-Ursache",
                    "confidence_score": 0.4,
                    "indicator_details": "schwach",
                },
                {
                    "event_id": event_id,
                    "root_cause": "A-Ursache",
                    "confidence_score": 0.9,
                    "indicator_details": "stark",
                },
            ],
        )
        c.execute(
            insert(RawTelemetry).values(
                turbine_id=T2,
                timestamp=now,
                wind_speed_ms=8.0,
                active_power_kw=750.0,
                pitch_angle_deg=0.0,
                generator_temp_c=60.0,
                yaw_error_deg=20.0,
                status_flag="OPERATING",
            )
        )
    yield {"event_id": event_id}
    wipe()


@pytest.fixture
def client(amqp_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    with TestClient(create_app(amqp_settings)) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_turbines_with_traffic_light_and_open_event(client: TestClient, data: Any) -> None:
    body = client.get("/api/v1/turbines").json()

    by_name = {t["name"]: t for t in body["items"]}
    assert {"T1", "T2", "T3", "T4"} <= set(by_name)
    assert isinstance(body["backfill_running"], bool)
    t2 = by_name["T2"]
    assert t2["traffic_light"] == "red"
    assert t2["current_deviation_pct"] == pytest.approx(17.6)
    assert t2["open_event"]["reopen_count"] == 2
    assert t2["latest_bin_at"].startswith("2035-01-01T00:40:00")
    assert t2["latest_sample_at"].endswith("Z") or "+00:00" in t2["latest_sample_at"]


def test_telemetry_range_and_pagination(client: TestClient, data: Any) -> None:
    url = f"/api/v1/turbines/{T2}/telemetry"
    params = {
        "from": BIN0.isoformat(),
        "to": (BIN0 + 4 * STEP).isoformat(),
        "limit": 2,
        "offset": 1,
    }

    body = client.get(url, params=params).json()

    assert body["total"] == 4
    assert [b["timestamp"][:16] for b in body["items"]] == ["2035-01-01T00:10", "2035-01-01T00:20"]
    assert body["items"][1]["filter_reason"] == "storm"
    assert body["items"][1]["is_valid"] is False


def test_telemetry_empty_range(client: TestClient, data: Any) -> None:
    params = {"from": "2040-01-01T00:00:00+00:00"}
    body = client.get(f"/api/v1/turbines/{T2}/telemetry", params=params).json()

    assert body == {"items": [], "total": 0, "limit": 1000, "offset": 0}


@pytest.mark.parametrize("path", ["telemetry", "power-curve"])
def test_unknown_turbine_is_404(client: TestClient, path: str) -> None:
    assert client.get(f"/api/v1/turbines/{UNKNOWN}/{path}").status_code == 404


@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/turbines/not-a-uuid/telemetry",
        f"/api/v1/turbines/{T2}/telemetry?limit=0",
        f"/api/v1/turbines/{T2}/telemetry?limit=99999",
        f"/api/v1/turbines/{T2}/telemetry?from=2035-01-01T00:00:00",  # naive
        "/api/v1/events?severity=critical",
        "/api/v1/events/not-a-uuid",
    ],
)
def test_invalid_parameters_are_422(client: TestClient, url: str) -> None:
    assert client.get(url).status_code == 422


def test_power_curve_has_reference_flags_and_expected_power(client: TestClient, data: Any) -> None:
    body = client.get(
        f"/api/v1/turbines/{T2}/power-curve", params={"from": BIN0.isoformat()}
    ).json()

    assert len(body["reference"]) == 13
    assert body["reference"][-1] == {"wind_speed_ms": 12.0, "power_kw": 2000.0}
    assert len(body["points"]) == 5 and body["truncated"] is False
    storm = body["points"][2]
    assert storm["is_valid"] is False and storm["filter_reason"] == "storm"
    assert body["points"][0]["expected_power_kw"] == pytest.approx(910.0)


def test_power_curve_truncates_to_latest_bins(client: TestClient, data: Any) -> None:
    params = {"from": BIN0.isoformat(), "limit": 2}
    body = client.get(f"/api/v1/turbines/{T2}/power-curve", params=params).json()

    assert body["truncated"] is True
    assert [p["timestamp"][:16] for p in body["points"]] == ["2035-01-01T00:30", "2035-01-01T00:40"]


def test_events_filters_and_pagination(client: TestClient, data: Any) -> None:
    base = "/api/v1/events"
    mine = client.get(base, params={"turbine_id": str(T2)}).json()
    medium_open = client.get(
        base, params={"turbine_id": str(T2), "severity": "medium", "status": "open"}
    ).json()
    none = client.get(base, params={"turbine_id": str(T2), "status": "closed"}).json()
    unknown = client.get(base, params={"turbine_id": str(UNKNOWN)}).json()

    assert mine["total"] == 1
    event = mine["items"][0]
    assert event["turbine_name"] == "T2" and event["reopen_count"] == 2
    assert event["end_time"] is None and event["status"] == "open"
    assert medium_open["total"] == 1
    assert none == {"items": [], "total": 0, "limit": 100, "offset": 0}
    assert unknown["total"] == 0
    assert client.get(base, params={"limit": 1}).json()["limit"] == 1


def test_event_detail_has_diagnoses_by_confidence(client: TestClient, data: Any) -> None:
    body = client.get(f"/api/v1/events/{data['event_id']}").json()

    assert [d["root_cause"] for d in body["diagnoses"]] == ["A-Ursache", "B-Ursache"]
    assert body["deviation_pct"] == pytest.approx(21.7)


def test_unknown_event_is_404(client: TestClient) -> None:
    assert client.get(f"/api/v1/events/{uuid.uuid4()}").status_code == 404


def test_pipeline_status_with_broker(client: TestClient, amqp_settings: Settings) -> None:  # noqa: F811
    body = client.get("/api/v1/pipeline/status").json()

    assert body["broker_available"] is True
    assert body["queue"]["name"] == amqp_settings.amqp_queue
    assert isinstance(body["queue"]["messages"], int)
    assert isinstance(body["dead_letter_queue"]["messages"], int)
    assert {t["name"] for t in body["turbines"]} >= {"T1", "T2", "T3", "T4"}


def test_pipeline_status_without_management_api_returns_partial_result(
    amqp_settings: Settings,  # noqa: F811
) -> None:
    unreachable = amqp_settings.model_copy(update={"rabbitmq_management_port": 1})
    with TestClient(create_app(unreachable)) as client:
        response = client.get("/api/v1/pipeline/status")

    body = response.json()
    assert response.status_code == 200
    assert body["broker_available"] is False
    assert body["broker_error"]
    assert body["queue"]["messages"] is None
    assert len(body["turbines"]) >= 4

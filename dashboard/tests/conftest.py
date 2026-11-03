from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import streamlit as st

from windmon_dashboard import api_client

PAGES = Path(__file__).resolve().parents[1] / "windmon_dashboard" / "pages"

T1 = "00000000-0000-4000-8000-000000000001"
T2 = "00000000-0000-4000-8000-000000000002"
EVENT = "11111111-1111-4111-8111-111111111111"

EVENT_SUMMARY = {
    "id": EVENT,
    "turbine_id": T2,
    "turbine_name": "T2",
    "start_time": "2026-10-31T16:10:00Z",
    "end_time": None,
    "status": "open",
    "severity": "medium",
    "deviation_pct": 21.7,
    "reopen_count": 2,
}


def _turbine(tid: str, name: str, light: str, event: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "id": tid,
        "name": name,
        "location": "Demo-Windpark (simuliert)",
        "rated_power_kw": 2000.0,
        "traffic_light": light,
        "latest_sample_at": "2026-11-03T12:00:00Z",
        "latest_received_at": "2026-11-03T12:00:05Z",
        "latest_bin_at": "2026-11-03T11:50:00Z",
        "current_deviation_pct": 17.4 if event else 0.8,
        "open_event": event,
    }


FULL = {
    "/api/v1/turbines": {
        "items": [_turbine(T1, "T1", "green", None), _turbine(T2, "T2", "red", EVENT_SUMMARY)],
        "backfill_running": True,
    },
    f"/api/v1/turbines/{T1}/power-curve": {
        "turbine_id": T1,
        "rated_power_kw": 2000.0,
        "reference": [
            {"wind_speed_ms": w, "power_kw": p} for w, p in [(3, 25), (8, 910), (12, 2000)]
        ],
        "points": [
            {
                "timestamp": "2026-11-03T11:40:00Z",
                "wind_speed_ms": 8.1,
                "active_power_kw": 930.0,
                "expected_power_kw": 944.0,
                "is_valid": True,
                "filter_reason": None,
                "deviation_pct": 1.5,
            },
            {
                "timestamp": "2026-11-03T11:50:00Z",
                "wind_speed_ms": 27.0,
                "active_power_kw": 0.0,
                "expected_power_kw": 2000.0,
                "is_valid": False,
                "filter_reason": "storm",
                "deviation_pct": None,
            },
        ],
        "truncated": False,
    },
    "/api/v1/events": {"items": [EVENT_SUMMARY], "total": 1, "limit": 500, "offset": 0},
    f"/api/v1/events/{EVENT}": EVENT_SUMMARY
    | {
        "diagnoses": [
            {
                "root_cause": "Fehlausrichtung der Gondel (Yaw-Error)",
                "confidence_score": 1.0,
                "indicator_details": "Mittlerer Yaw-Fehler 20,0° (Schwelle 8°).",
                "created_at": "2026-11-03T12:00:10Z",
            }
        ]
    },
    "/api/v1/pipeline/status": {
        "broker_available": True,
        "broker_error": None,
        "queue": {"name": "telemetry.raw", "messages": 12},
        "dead_letter_queue": {"name": "telemetry.dlq", "messages": 5565},
        "turbines": [
            {
                "turbine_id": T1,
                "name": "T1",
                "latest_bin_at": "2026-11-03T11:50:00Z",
                "latest_received_at": "2026-11-03T12:00:05Z",
            }
        ],
    },
}

EMPTY = {
    "/api/v1/turbines": {"items": [], "backfill_running": False},
    "/api/v1/events": {"items": [], "total": 0, "limit": 500, "offset": 0},
    "/api/v1/pipeline/status": {
        "broker_available": False,
        "broker_error": "ConnectError: refused",
        "queue": {"name": "telemetry.raw", "messages": None},
        "dead_letter_queue": {"name": "telemetry.dlq", "messages": None},
        "turbines": [],
    },
}


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[dict[str, Any] | None], None]]:
    """api(responses) serves the given path -> JSON map; api(None) = backend down."""

    def install(responses: dict[str, Any] | None) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if responses is None:
                raise httpx.ConnectError("connection refused", request=request)
            if request.url.path not in responses:
                return httpx.Response(404, json={"detail": "not found"})
            return httpx.Response(200, json=responses[request.url.path])

        monkeypatch.setattr(api_client, "TRANSPORT", httpx.MockTransport(handler))
        st.cache_data.clear()

    yield install
    st.cache_data.clear()

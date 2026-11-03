"""The dashboard's only way to data: the backend HTTP API (no database access).

Responses are cached briefly (st.cache_data, DASHBOARD_CACHE_TTL_S) so several
widgets on a page and the auto-refresh do not hammer the API.
"""

import os
from datetime import datetime
from typing import Any

import httpx
import streamlit as st

# Tests replace this with an httpx.MockTransport
TRANSPORT: httpx.BaseTransport | None = None

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")
TIMEOUT_S = float(os.environ.get("DASHBOARD_API_TIMEOUT_S", "5"))
CACHE_TTL_S = float(os.environ.get("DASHBOARD_CACHE_TTL_S", "5"))


class ApiError(Exception):
    """Backend not reachable or answered with an error; shown to the user, never raised."""


def _get(path: str, params: dict[str, Any] | None = None) -> Any:
    try:
        with httpx.Client(base_url=API_BASE_URL, timeout=TIMEOUT_S, transport=TRANSPORT) as client:
            response = client.get(f"/api/v1{path}", params=params)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        raise ApiError(f"Backend antwortet mit HTTP {exc.response.status_code} für {path}") from exc
    except httpx.HTTPError as exc:
        raise ApiError(f"Backend nicht erreichbar ({API_BASE_URL}): {type(exc).__name__}") from exc


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def turbines() -> dict[str, Any]:
    return dict(_get("/turbines"))


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def power_curve(turbine_id: str, start: datetime | None = None) -> dict[str, Any]:
    params = {"from": start.isoformat()} if start else None
    return dict(_get(f"/turbines/{turbine_id}/power-curve", params))


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def events(
    turbine_id: str | None = None, status: str | None = None, severity: str | None = None
) -> dict[str, Any]:
    params = {"turbine_id": turbine_id, "status": status, "severity": severity, "limit": 500}
    return dict(_get("/events", {k: v for k, v in params.items() if v is not None}))


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def event(event_id: str) -> dict[str, Any]:
    return dict(_get(f"/events/{event_id}"))


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def pipeline() -> dict[str, Any]:
    return dict(_get("/pipeline/status"))

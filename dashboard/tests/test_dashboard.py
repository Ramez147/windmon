from collections.abc import Callable
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

from tests.conftest import EMPTY, EVENT, FULL, PAGES
from windmon_dashboard import api_client, ui

Api = Callable[[dict[str, Any] | None], None]
PAGE_FILES = ["overview.py", "power_curve.py", "events.py", "pipeline.py"]


def run(page: str) -> AppTest:
    app = AppTest.from_file(str(PAGES / page), default_timeout=30)
    return app.run()


def texts(app: AppTest) -> str:
    parts = [m.value for m in app.markdown] + [s.value for s in app.subheader]
    parts += [i.value for i in app.info] + [w.value for w in app.warning]
    parts += [m.label + " " + str(m.value) for m in app.metric]
    return "\n".join(str(p) for p in parts)


# --- api client --------------------------------------------------------------------


def test_client_returns_json(api: Api) -> None:
    api(FULL)

    assert api_client.turbines()["backfill_running"] is True
    assert api_client.event(EVENT)["diagnoses"][0]["confidence_score"] == 1.0


def test_client_maps_connection_error_to_api_error(api: Api) -> None:
    api(None)

    with pytest.raises(api_client.ApiError, match="nicht erreichbar"):
        api_client.pipeline()


def test_client_maps_http_error_to_api_error(api: Api) -> None:
    api({})

    with pytest.raises(api_client.ApiError, match="HTTP 404"):
        api_client.turbines()


def test_client_drops_empty_filters(api: Api) -> None:
    api(FULL)

    assert api_client.events(None, "open", None)["total"] == 1


# --- pages ---------------------------------------------------------------------------


@pytest.mark.parametrize("page", PAGE_FILES)
def test_every_page_renders_with_data(api: Api, page: str) -> None:
    api(FULL)

    app = run(page)

    assert not app.exception
    assert not app.error


@pytest.mark.parametrize("page", PAGE_FILES)
def test_every_page_renders_without_data(api: Api, page: str) -> None:
    api(EMPTY)

    app = run(page)

    assert not app.exception
    assert not app.error


@pytest.mark.parametrize("page", PAGE_FILES)
def test_every_page_shows_clear_error_when_backend_is_down(api: Api, page: str) -> None:
    api(None)

    app = run(page)

    assert not app.exception
    assert "Daten derzeit nicht verfügbar" in app.error[0].value


def test_overview_shows_traffic_light_event_and_backfill_hint(api: Api) -> None:
    api(FULL)

    content = texts(run("overview.py"))

    assert "🔴 T2" in content and "🟢 T1" in content
    assert "Backfill" in content
    assert "Offenes Event" in content and "mittel" in content


def test_events_page_explains_diagnosis_and_interruptions(api: Api) -> None:
    api(FULL)

    app = run("events.py")
    content = texts(app)

    assert "Fehlausrichtung der Gondel (Yaw-Error)" in content
    assert "Event wurde 2× kurz unterbrochen" in content
    assert "Was bedeutet das?" in content
    assert app.dataframe


def test_pipeline_page_warns_when_broker_is_unavailable(api: Api) -> None:
    api(EMPTY)

    assert "RabbitMQ-Management nicht erreichbar" in texts(run("pipeline.py"))


def test_power_curve_page_draws_chart(api: Api) -> None:
    api(FULL)

    app = run("power_curve.py")

    assert app.selectbox[0].value == "T1"
    assert app.get("plotly_chart")
    assert "1 gültig, 1 gefiltert" in app.caption[-1].value


def test_number_and_time_formatting() -> None:
    assert ui.fmt_pct(17.36) == "17,4 %"
    assert ui.fmt_pct(None) == "–"
    assert ui.fmt_time("2026-11-03T12:00:00Z") == "03.11.2026 12:00 UTC"

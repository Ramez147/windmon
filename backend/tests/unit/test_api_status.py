from datetime import UTC, datetime, timedelta

import pytest

from app.api.status import TrafficLight, backfill_running, traffic_light
from app.core.enums import Severity

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)
STALE = timedelta(minutes=30)


@pytest.mark.parametrize(
    ("severity", "light"),
    [
        (None, TrafficLight.GREEN),
        (Severity.LOW, TrafficLight.YELLOW),
        (Severity.MEDIUM, TrafficLight.RED),
        (Severity.HIGH, TrafficLight.RED),
    ],
)
def test_traffic_light_follows_open_event_severity(
    severity: Severity | None, light: TrafficLight
) -> None:
    assert traffic_light(NOW - timedelta(minutes=5), severity, NOW, STALE) is light


def test_no_data_for_thirty_minutes_is_grey_even_with_open_event() -> None:
    assert (
        traffic_light(NOW - timedelta(minutes=31), Severity.HIGH, NOW, STALE) is TrafficLight.GREY
    )
    assert traffic_light(None, None, NOW, STALE) is TrafficLight.GREY


def test_exactly_thirty_minutes_is_not_yet_grey() -> None:
    assert traffic_light(NOW - STALE, None, NOW, STALE) is TrafficLight.GREEN


def test_backfill_running_when_old_data_is_still_arriving() -> None:
    lag, recent = timedelta(minutes=5), timedelta(minutes=2)

    assert backfill_running(NOW - timedelta(days=3), NOW - timedelta(seconds=5), NOW, lag, recent)
    assert not backfill_running(NOW - timedelta(seconds=20), NOW, NOW, lag, recent)  # live
    assert not backfill_running(NOW - timedelta(days=3), NOW - timedelta(hours=1), NOW, lag, recent)
    assert not backfill_running(None, None, NOW, lag, recent)

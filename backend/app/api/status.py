"""Pure helpers for the turbine overview: traffic light (B15) and backfill detection."""

from datetime import datetime, timedelta
from enum import StrEnum

from app.core.enums import Severity


class TrafficLight(StrEnum):
    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"
    GREY = "grey"


def traffic_light(
    latest_sample: datetime | None,
    open_severity: Severity | None,
    now: datetime,
    stale_after: timedelta,
) -> TrafficLight:
    """grey = no data for `stale_after` (latest sample time vs. wall clock),
    red = open event medium/high, yellow = open event low, green = no open event."""
    if latest_sample is None or now - latest_sample > stale_after:
        return TrafficLight.GREY
    if open_severity in (Severity.MEDIUM, Severity.HIGH):
        return TrafficLight.RED
    if open_severity is Severity.LOW:
        return TrafficLight.YELLOW
    return TrafficLight.GREEN


def backfill_running(
    latest_sample: datetime | None,
    latest_received: datetime | None,
    now: datetime,
    lag: timedelta,
    recent: timedelta,
) -> bool:
    """Data is still arriving (received recently) but its event time lags the wall
    clock: the simulator is replaying history, so 'grey' is expected for now."""
    if latest_sample is None or latest_received is None:
        return False
    return now - latest_received <= recent and now - latest_sample > lag

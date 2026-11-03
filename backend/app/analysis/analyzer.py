"""Window and event lifecycle of the power curve analyzer (SPEC §5.2). Pure.

`step` consumes one bin (in event-time order) and returns the new state plus the
event actions to persist. All state is plain data that the adapter rebuilds from
the database on every run; nothing lives in memory between runs:
- window: last `window_bins` assessable bins, reset when more than
  `max_gap_bins` bins (event time) lie between two of them
- open_event: the turbine's open event (start, running maximum, severity)
- last_assessable_end: end of the latest assessable bin (for the stale close)
- last_closed: the latest closed event; a new event within EVENT_MERGE_GAP_HOURS
  after a (non-stale) close reopens it instead (flutter around the threshold)

Assessable = valid bin with P_soll >= MIN_EXPECTED_POWER_PCT (deviation known).
Only assessable bins enter the window; filtered bins can never trigger.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from statistics import fmean

from app.core.enums import Severity


@dataclass(frozen=True)
class AnalyzerConfig:
    bin_size_s: int
    window_bins: int
    max_gap_bins: int
    min_expected_power_pct: float
    threshold_pct: float
    close_threshold_pct: float
    severity_medium_pct: float
    severity_high_pct: float
    stale_close_hours: float
    merge_gap_hours: float


@dataclass(frozen=True)
class BinInput:
    timestamp: datetime
    deviation_pct: float | None  # None: invalid or not assessable


@dataclass(frozen=True)
class WindowEntry:
    timestamp: datetime
    deviation_pct: float


@dataclass(frozen=True)
class OpenEvent:
    start_time: datetime
    deviation_pct: float  # maximum of the window mean over the event's life
    severity: Severity


@dataclass(frozen=True)
class ClosedEvent:
    """The turbine's most recently closed event (candidate for reopening)."""

    event: OpenEvent
    end_time: datetime
    stale: bool  # closed after STALE hours without assessable bins: never reopened


@dataclass(frozen=True)
class AnalyzerState:
    window: tuple[WindowEntry, ...] = ()
    open_event: OpenEvent | None = None
    last_assessable_end: datetime | None = None
    last_closed: ClosedEvent | None = None


@dataclass(frozen=True)
class EventOpened:
    event: OpenEvent


@dataclass(frozen=True)
class EventReopened:
    """The last closed event is continued instead of opening a new one (merge rule)."""

    event: OpenEvent


@dataclass(frozen=True)
class EventContinued:
    event: OpenEvent


@dataclass(frozen=True)
class EventClosed:
    end_time: datetime
    stale: bool  # closed after STALE hours of event time without assessable bins


Action = EventOpened | EventReopened | EventContinued | EventClosed


def severity_for(deviation: float, config: AnalyzerConfig) -> Severity:
    """[threshold, medium) low, [medium, high] medium, > high high."""
    if deviation > config.severity_high_pct:
        return Severity.HIGH
    if deviation >= config.severity_medium_pct:
        return Severity.MEDIUM
    return Severity.LOW


def _push(
    window: tuple[WindowEntry, ...], entry: WindowEntry, config: AnalyzerConfig
) -> tuple[WindowEntry, ...]:
    if window:
        missing = (entry.timestamp - window[-1].timestamp) / timedelta(
            seconds=config.bin_size_s
        ) - 1
        if missing > config.max_gap_bins:
            return (entry,)
    return (*window, entry)[-config.window_bins :]


def rebuild_window(
    entries: Sequence[WindowEntry], config: AnalyzerConfig
) -> tuple[WindowEntry, ...]:
    """Window from the latest assessable bins (ascending), gap rule applied."""
    window: tuple[WindowEntry, ...] = ()
    for entry in entries:
        window = _push(window, entry, config)
    return window


def _mergeable(
    previous: ClosedEvent | None, window_start: datetime, config: AnalyzerConfig
) -> bool:
    """Reopen instead of opening: the last close was a recovery (not stale) and ended at
    most EVENT_MERGE_GAP_HOURS (event time) before the triggering window begins."""
    if previous is None or previous.stale:
        return False
    return window_start - previous.end_time <= timedelta(hours=config.merge_gap_hours)


def step(
    state: AnalyzerState, bin_: BinInput, config: AnalyzerConfig
) -> tuple[AnalyzerState, list[Action]]:
    actions: list[Action] = []
    bin_end = bin_.timestamp + timedelta(seconds=config.bin_size_s)
    open_event = state.open_event

    # Stale close by event time only: bins must keep arriving for time to pass
    if (
        open_event is not None
        and state.last_assessable_end is not None
        and bin_end - state.last_assessable_end >= timedelta(hours=config.stale_close_hours)
    ):
        actions.append(EventClosed(end_time=state.last_assessable_end, stale=True))
        last_closed = ClosedEvent(open_event, state.last_assessable_end, stale=True)
        state = replace(state, last_closed=last_closed)
        open_event = None

    if bin_.deviation_pct is None:
        return replace(state, open_event=open_event), actions

    window = _push(state.window, WindowEntry(bin_.timestamp, bin_.deviation_pct), config)
    new_state = AnalyzerState(
        window=window,
        open_event=open_event,
        last_assessable_end=bin_end,
        last_closed=state.last_closed,
    )
    if len(window) < config.window_bins:
        return new_state, actions

    mean = fmean(e.deviation_pct for e in window)
    if open_event is None:
        if mean > config.threshold_pct:
            previous = state.last_closed
            if _mergeable(previous, window[0].timestamp, config):
                assert previous is not None
                peak = max(previous.event.deviation_pct, mean)
                event = replace(
                    previous.event, deviation_pct=peak, severity=severity_for(peak, config)
                )
                actions.append(EventReopened(event))
            else:
                event = OpenEvent(window[0].timestamp, mean, severity_for(mean, config))
                actions.append(EventOpened(event))
            new_state = replace(new_state, open_event=event)
    elif mean < config.close_threshold_pct:
        actions.append(EventClosed(end_time=bin_end, stale=False))
        new_state = replace(
            new_state, open_event=None, last_closed=ClosedEvent(open_event, bin_end, stale=False)
        )
    else:
        peak = max(open_event.deviation_pct, mean)
        event = replace(open_event, deviation_pct=peak, severity=severity_for(peak, config))
        actions.append(EventContinued(event))
        new_state = replace(new_state, open_event=event)
    return new_state, actions

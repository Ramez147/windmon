"""Power curve analyzer (SPEC §5.2): pure interpolation, deviation, window and event lifecycle."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.analysis.analyzer import (
    AnalyzerConfig,
    AnalyzerState,
    BinInput,
    EventClosed,
    EventContinued,
    EventOpened,
    EventReopened,
    OpenEvent,
    WindowEntry,
    rebuild_window,
    severity_for,
    step,
)
from app.analysis.power_curve import ReferenceCurve, deviation_pct
from app.core.enums import Severity

CURVE = ReferenceCurve(
    wind_speeds=(0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12),
    powers=(0, 0, 0, 25, 100, 220, 390, 620, 910, 1250, 1600, 1870, 2000),
    rated_power_kw=2000.0,
    cut_in_speed_ms=3.0,
)
CONFIG = AnalyzerConfig(
    bin_size_s=600,
    window_bins=2,
    max_gap_bins=3,
    min_expected_power_pct=5.0,
    threshold_pct=12.0,
    close_threshold_pct=10.0,
    severity_medium_pct=20.0,
    severity_high_pct=35.0,
    stale_close_hours=24.0,
    merge_gap_hours=24.0,
)
T0 = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
BIN = timedelta(minutes=10)

Action = EventOpened | EventReopened | EventContinued | EventClosed


def run(
    deviations: list[float | None],
    state: AnalyzerState | None = None,
    start: datetime = T0,
    config: AnalyzerConfig = CONFIG,
) -> tuple[AnalyzerState, list[tuple[int, Action]]]:
    """Feed consecutive bins; returns final state and (bin index, action) pairs."""
    state = state or AnalyzerState()
    actions: list[tuple[int, Action]] = []
    for i, dev in enumerate(deviations):
        state, new = step(state, BinInput(timestamp=start + i * BIN, deviation_pct=dev), config)
        actions.extend((i, a) for a in new)
    return state, actions


def kinds(actions: list[tuple[int, Action]]) -> list[tuple[int, str]]:
    return [(i, type(a).__name__) for i, a in actions]


# --- interpolation ---------------------------------------------------------


@pytest.mark.parametrize(
    ("wind", "expected"),
    [
        (8.0, 910.0),  # support point
        (8.5, 1080.0),  # midpoint 910..1250
        (3.5, 62.5),
        (3.0, 25.0),  # exactly cut-in
        (12.0, 2000.0),  # rated wind
        (14.0, 2000.0),  # above rated: constant rated power
        (24.9, 2000.0),
    ],
)
def test_expected_power_interpolates_linearly(wind: float, expected: float) -> None:
    assert CURVE.expected_power(wind) == pytest.approx(expected)


def test_expected_power_is_zero_below_cut_in() -> None:
    # the curve alone would give 12.5 kW at 2.5 m/s
    assert CURVE.expected_power(2.5) == 0.0
    assert CURVE.expected_power(0.0) == 0.0


def test_deviation_is_relative_shortfall_in_percent() -> None:
    assert deviation_pct(910.0, 728.0, 2000.0, 5.0) == pytest.approx(20.0)
    assert deviation_pct(1000.0, 1100.0, 2000.0, 5.0) == pytest.approx(-10.0)


def test_deviation_needs_minimum_expected_power() -> None:
    assert deviation_pct(99.9, 0.0, 2000.0, 5.0) is None
    assert deviation_pct(100.0, 90.0, 2000.0, 5.0) == pytest.approx(10.0)


# --- severity --------------------------------------------------------------


@pytest.mark.parametrize(
    ("deviation", "severity"),
    [
        (12.01, Severity.LOW),
        (19.99, Severity.LOW),
        (20.0, Severity.MEDIUM),
        (34.99, Severity.MEDIUM),
        (35.0, Severity.MEDIUM),
        (35.01, Severity.HIGH),
        (80.0, Severity.HIGH),
    ],
)
def test_severity_bounds(deviation: float, severity: Severity) -> None:
    assert severity_for(deviation, CONFIG) is severity


# --- events (SPEC §10) -----------------------------------------------------


def test_eleven_percent_never_triggers() -> None:
    _, actions = run([11.0] * 20)

    assert actions == []


def test_thirteen_percent_over_the_window_triggers_once() -> None:
    _, actions = run([0.0, 13.0, 13.0, 13.0])

    assert kinds(actions) == [(2, "EventOpened"), (3, "EventContinued")]
    opened = actions[0][1]
    assert isinstance(opened, EventOpened)
    assert opened.event.start_time == T0 + BIN  # first bin of the triggering window
    assert opened.event.deviation_pct == pytest.approx(13.0)
    assert opened.event.severity is Severity.LOW


def test_single_bin_needs_a_full_window() -> None:
    _, actions = run([13.0])

    assert actions == []


def test_gust_shorter_than_five_minutes_does_not_trigger() -> None:
    # 15 % for < 5 min shows up as ~7.5 % in the 10-minute mean
    _, actions = run([0.5, -0.3, 7.5, 0.2, 0.1, 7.5, -0.4])

    assert actions == []


def test_stress_gust_of_thirty_percent_on_healthy_turbine_does_not_trigger() -> None:
    # 30 % for 3 min = up to 9 % in one 10-min bin. Worst case on top: the positive
    # bias near rated wind (+3.7 %, M5) in both window bins -> mean (12.7 + 3.7) / 2.
    # Measured in the stack (M6): max window mean with a 30 % gust 9.23 % (T1),
    # i.e. 2.77 percentage points below the 12 % threshold.
    one_bin: list[float | None] = [0.5, 3.7, 9.0 + 3.7, 3.7, 0.2]
    split: list[float | None] = [0.5, 4.5 + 3.7, 4.5 + 3.7, 0.3]  # gust across a bin boundary

    assert run(one_bin)[1] == []
    assert run(split)[1] == []


def test_deviation_oscillating_between_nine_and_thirteen_stays_one_event() -> None:
    # window means after opening: 11, 11, 11, ... -> never below close (10)
    series: list[float | None] = [13.0, 13.0, *([9.0, 13.0] * 6)]
    _, actions = run(series)

    assert [k for _, k in kinds(actions)].count("EventOpened") == 1
    assert "EventClosed" not in [k for _, k in kinds(actions)]


def test_oscillating_event_closes_once_it_falls_below_close_threshold() -> None:
    _, actions = run([13.0, 13.0, 9.0, 13.0, 9.0, 9.0])

    assert [k for _, k in kinds(actions)] == ["EventOpened"] + ["EventContinued"] * 3 + [
        "EventClosed"
    ]
    closed = actions[-1][1]
    assert isinstance(closed, EventClosed)
    assert closed.end_time == T0 + 6 * BIN


def test_filtered_bins_never_trigger() -> None:
    # storm / low wind / status: not assessable, regardless of the actual power
    _, actions = run([None] * 30)

    assert actions == []


def test_bins_below_min_expected_power_do_not_count_in_window() -> None:
    _, actions = run([13.0, None, None, 13.0])

    assert kinds(actions) == [(3, "EventOpened")]
    opened = actions[0][1]
    assert isinstance(opened, EventOpened)
    assert opened.event.start_time == T0


def test_gap_of_three_bins_keeps_the_window() -> None:
    _, actions = run([13.0, None, None, None, 13.0])

    assert kinds(actions) == [(4, "EventOpened")]


def test_gap_of_more_than_three_bins_resets_the_window() -> None:
    _, actions = run([13.0, None, None, None, None, 13.0])

    assert actions == []


def test_gap_by_missing_bins_resets_the_window() -> None:
    state, first = step(AnalyzerState(), BinInput(T0, 13.0), CONFIG)
    state, second = step(state, BinInput(T0 + 5 * BIN, 13.0), CONFIG)

    assert first == [] and second == []
    assert [e.timestamp for e in state.window] == [T0 + 5 * BIN]


def test_event_closes_below_close_threshold_with_end_of_last_bin() -> None:
    _, actions = run([20.0, 20.0, 10.0, 10.0, 9.0])

    # mean 15 -> continue; mean 10 is not < 10 -> continue; mean 9.5 -> close
    assert kinds(actions) == [
        (1, "EventOpened"),
        (2, "EventContinued"),
        (3, "EventContinued"),
        (4, "EventClosed"),
    ]
    closed = actions[-1][1]
    assert isinstance(closed, EventClosed)
    assert closed.end_time == T0 + 5 * BIN
    assert closed.stale is False


def test_hysteresis_between_ten_and_twelve_percent() -> None:
    # 11 % keeps an open event alive but would not have opened one
    _, actions = run([15.0, 15.0, 11.0, 11.0, 11.0])

    assert [k for _, k in kinds(actions)] == ["EventOpened"] + ["EventContinued"] * 3


def test_severity_and_deviation_follow_the_maximum_only_upwards() -> None:
    _, actions = run([13.0, 13.0, 25.0, 25.0, 40.0, 40.0, 15.0, 15.0])

    events = [a.event for _, a in actions if isinstance(a, EventOpened | EventContinued)]
    # window means: 13, 19, 25, 32.5, 40, 27.5, 15
    assert [e.severity for e in events] == [
        Severity.LOW,
        Severity.LOW,
        Severity.MEDIUM,
        Severity.MEDIUM,
        Severity.HIGH,
        Severity.HIGH,
        Severity.HIGH,
    ]
    assert events[-1].deviation_pct == pytest.approx(40.0)


def test_exactly_twenty_and_thirty_five_percent_are_medium() -> None:
    _, at_20 = run([20.0, 20.0])
    _, at_35 = run([35.0, 35.0])

    assert isinstance(at_20[0][1], EventOpened) and at_20[0][1].event.severity is Severity.MEDIUM
    assert isinstance(at_35[0][1], EventOpened) and at_35[0][1].event.severity is Severity.MEDIUM


def test_without_merging_a_new_event_opens_after_close() -> None:
    no_merge = replace(CONFIG, merge_gap_hours=0.0)

    _, actions = run([15.0, 15.0, 0.0, 0.0, 0.0, 15.0, 15.0], config=no_merge)

    assert [k for _, k in kinds(actions)].count("EventOpened") == 2


# --- merging (EVENT_MERGE_GAP_HOURS, event time) ----------------------------------


def test_flutter_within_merge_gap_reopens_the_same_event() -> None:
    _, actions = run([15.0, 15.0, 0.0, 0.0, 15.0, 15.0, 0.0, 0.0, 14.0, 14.0])

    names = [k for _, k in kinds(actions)]
    assert names.count("EventOpened") == 1
    assert names.count("EventReopened") == 2
    reopened = [a for _, a in actions if isinstance(a, EventReopened)]
    assert all(r.event.start_time == T0 for r in reopened)  # start stays


def test_reopen_keeps_maximum_and_severity_only_goes_up() -> None:
    _, actions = run([40.0, 40.0, 0.0, 0.0, 15.0, 15.0])

    [reopened] = [a for _, a in actions if isinstance(a, EventReopened)]
    assert reopened.event.deviation_pct == pytest.approx(40.0)
    assert reopened.event.severity is Severity.HIGH


def test_reopen_raises_maximum_and_severity() -> None:
    state, actions = run([15.0, 15.0, 0.0, 0.0, 30.0, 30.0])

    # reopened at window mean (0 + 30) / 2 = 15, continued at (30 + 30) / 2 = 30
    assert [k for _, k in kinds(actions)][-2:] == ["EventReopened", "EventContinued"]
    assert state.open_event is not None
    assert state.open_event.start_time == T0
    assert state.open_event.deviation_pct == pytest.approx(30.0)
    assert state.open_event.severity is Severity.MEDIUM


def test_gap_beyond_merge_window_opens_a_new_event() -> None:
    # close at end of bin 3; window of the next disturbance starts 24 h + 10 min later
    quiet = [0.0] * (24 * 6 + 1)
    _, actions = run([15.0, 15.0, 0.0, 0.0, *quiet, 15.0, 15.0])

    assert [k for _, k in kinds(actions) if k != "EventContinued"] == [
        "EventOpened",
        "EventClosed",
        "EventOpened",
    ]


def test_gap_of_exactly_merge_window_still_merges() -> None:
    quiet = [0.0] * (24 * 6 - 1)  # next window starts exactly 24 h after the close
    _, actions = run([15.0, 15.0, 0.0, 0.0, *quiet, 15.0, 15.0])

    assert "EventReopened" in [k for _, k in kinds(actions)]


def test_two_disturbances_thirty_hours_apart_are_two_events() -> None:
    quiet = [0.0] * (30 * 6)
    _, actions = run([20.0, 20.0, 0.0, 0.0, *quiet, 20.0, 20.0])

    assert [k for _, k in kinds(actions)].count("EventOpened") == 2
    assert "EventReopened" not in [k for _, k in kinds(actions)]


def test_stale_closed_event_is_never_reopened() -> None:
    # open, then 24 h without assessable bins -> stale close; the next disturbance
    # follows immediately (its window starts only 23 h 50 min after the stale end)
    bins_per_day = 24 * 6
    series: list[float | None] = [15.0, 15.0, *([None] * (bins_per_day - 1)), 15.0, 15.0]

    _, actions = run(series)

    names = [k for _, k in kinds(actions)]
    assert names == ["EventOpened", "EventClosed", "EventOpened"]
    closed = next(a for _, a in actions if isinstance(a, EventClosed))
    assert closed.stale is True


# --- stale close (event time only) -----------------------------------------


def test_open_event_without_valid_bins_closes_after_24h_event_time() -> None:
    bins_per_day = 24 * 6
    state, actions = run([15.0, 15.0] + [None] * (bins_per_day - 1))
    assert kinds(actions) == [(1, "EventOpened")]  # 23h50 after the last valid bin: open

    state, more = step(state, BinInput(T0 + (bins_per_day + 1) * BIN, None), CONFIG)

    [closed] = more
    assert isinstance(closed, EventClosed)
    assert closed.stale is True
    assert closed.end_time == T0 + 2 * BIN  # end of the last assessable bin
    assert state.open_event is None


def test_without_new_bins_an_open_event_stays_open() -> None:
    # no wall clock anywhere: nothing happens unless bins arrive
    state, _ = run([15.0, 15.0])

    assert state.open_event is not None


# --- restart safety --------------------------------------------------------


def test_rebuild_window_keeps_last_n_and_applies_gap_rule() -> None:
    entries = [WindowEntry(T0 + i * BIN, 1.0) for i in (0, 1, 7, 8)]

    assert [e.timestamp for e in rebuild_window(entries, CONFIG)] == [T0 + 7 * BIN, T0 + 8 * BIN]
    assert [e.timestamp for e in rebuild_window(entries[:2], CONFIG)] == [T0, T0 + BIN]
    gap = [WindowEntry(T0, 1.0), WindowEntry(T0 + 5 * BIN, 1.0)]
    assert [e.timestamp for e in rebuild_window(gap, CONFIG)] == [T0 + 5 * BIN]


def test_split_run_with_rebuilt_state_matches_continuous_run() -> None:
    series: list[float | None] = [0, 13, 14, None, 25, 9, 8, None, None, 30, 30, 5, 2, 13, None]
    series += [0.0] * 150 + [20, 20, 0, 0, 15, 15]  # a new event and a reopen
    _, continuous = run(series)

    for cut in range(1, len(series)):
        state, first = run(series[:cut])
        # what a fresh run reconstructs from the database
        history = [
            WindowEntry(T0 + i * BIN, d) for i, d in enumerate(series[:cut]) if d is not None
        ]
        last_end = history[-1].timestamp + BIN if history else None
        rebuilt = AnalyzerState(
            window=rebuild_window(history[-CONFIG.window_bins :], CONFIG),
            open_event=state.open_event,
            last_assessable_end=last_end,
            last_closed=state.last_closed,  # from the latest closed event row
        )
        _, second = run(series[cut:], rebuilt, start=T0 + cut * BIN)

        assert first + [(i + cut, a) for i, a in second] == continuous, f"cut at {cut}"


def test_open_event_state_is_plain_data() -> None:
    event = OpenEvent(start_time=T0, deviation_pct=13.0, severity=Severity.LOW)

    assert AnalyzerState(open_event=event).open_event == event

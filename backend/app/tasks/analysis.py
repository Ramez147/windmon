"""Power curve analysis job: DB adapter around app.analysis (Celery-free, testable).

One run for one turbine, in ONE transaction:
  advisory xact lock (per turbine) -> rebuild state from the DB -> step through all
  bins with analyzed_at IS NULL in event-time order -> persist deviations, events
  and analyzed_at -> commit.
A crash rolls everything back; the next run redoes exactly the same work, so the
result is independent of kills and of how often/in which order tasks arrive.
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, text

from app.analysis.analyzer import (
    AnalyzerConfig,
    AnalyzerState,
    BinInput,
    EventClosed,
    EventContinued,
    EventOpened,
    EventReopened,
    rebuild_window,
    step,
)
from app.analysis.power_curve import deviation_pct
from app.core.config import Settings
from app.repositories import analysis as repo

logger = logging.getLogger(__name__)


@dataclass
class AnalysisResult:
    bins: int = 0
    assessable: int = 0
    opened: int = 0
    reopened: int = 0
    closed: int = 0
    # events opened or continued in this run: candidates for (re-)diagnosis
    events_to_diagnose: list[uuid.UUID] = field(default_factory=list)
    more_pending: bool = False


def lock_turbine(connection: Connection, turbine_id: uuid.UUID) -> None:
    """Serialize analysis and diagnosis per turbine (blocking advisory xact lock).

    Released at commit/rollback, also when the worker process dies.
    """
    connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"windmon.analysis.{turbine_id}"},
    )


def analyzer_config(settings: Settings) -> AnalyzerConfig:
    return AnalyzerConfig(
        bin_size_s=settings.bin_size_s,
        window_bins=settings.analysis_window_bins,
        max_gap_bins=settings.analysis_max_gap_bins,
        min_expected_power_pct=settings.min_expected_power_pct,
        threshold_pct=settings.deviation_threshold_pct,
        close_threshold_pct=settings.close_threshold_pct,
        severity_medium_pct=settings.severity_medium_pct,
        severity_high_pct=settings.severity_high_pct,
        stale_close_hours=settings.event_stale_close_hours,
        merge_gap_hours=settings.event_merge_gap_hours,
    )


def analyze_turbine(engine: Engine, settings: Settings, turbine_id: uuid.UUID) -> AnalysisResult:
    config = analyzer_config(settings)
    result = AnalysisResult()
    with engine.begin() as connection:
        lock_turbine(connection, turbine_id)
        pending = repo.pending_bins(connection, turbine_id, settings.analysis_max_bins_per_run + 1)
        result.more_pending = len(pending) > settings.analysis_max_bins_per_run
        pending = pending[: settings.analysis_max_bins_per_run]
        if not pending:
            return result

        curve = repo.reference_curve(connection, turbine_id)
        first = pending[0].timestamp
        history = repo.assessable_history(connection, turbine_id, first, config.window_bins)
        current = repo.open_event(connection, turbine_id)
        event_id = current[0] if current else None
        closed = repo.last_closed_event(connection, turbine_id)
        closed_id = closed[0] if closed else None
        state = AnalyzerState(
            last_closed=closed[1] if closed else None,
            window=rebuild_window(history, config),
            open_event=current[1] if current else None,
            last_assessable_end=repo.last_assessable_end(
                connection, turbine_id, first, config.bin_size_s
            ),
        )

        analyzed_at = datetime.now(UTC)
        updates: list[dict[str, Any]] = []
        diagnose: dict[uuid.UUID, None] = {}  # ordered set
        for row in pending:
            deviation = None
            if row.is_valid:
                deviation = deviation_pct(
                    curve.expected_power(row.wind_speed_ms),
                    row.active_power_kw,
                    curve.rated_power_kw,
                    config.min_expected_power_pct,
                )
            updates.append({"bin_id": row.id, "deviation": deviation, "analyzed": analyzed_at})
            result.assessable += deviation is not None

            state, actions = step(state, BinInput(row.timestamp, deviation), config)
            for action in actions:
                if isinstance(action, EventOpened):
                    event_id = repo.insert_event(connection, turbine_id, action.event)
                    diagnose[event_id] = None
                    result.opened += 1
                    logger.warning(
                        "underperformance event opened: turbine %s since %s, %.1f %% (%s)",
                        turbine_id,
                        action.event.start_time.isoformat(),
                        action.event.deviation_pct,
                        action.event.severity,
                    )
                elif isinstance(action, EventReopened):
                    assert closed_id is not None
                    event_id = closed_id
                    repo.reopen_event(connection, event_id, action.event)
                    diagnose[event_id] = None
                    result.reopened += 1
                    logger.info(
                        "underperformance event reopened (merge): turbine %s since %s",
                        turbine_id,
                        action.event.start_time.isoformat(),
                    )
                elif isinstance(action, EventContinued):
                    assert event_id is not None
                    repo.update_event(connection, event_id, action.event)
                    diagnose[event_id] = None
                elif isinstance(action, EventClosed):
                    assert event_id is not None
                    repo.close_event(connection, event_id, action.end_time, action.stale)
                    closed_id = event_id
                    result.closed += 1
                    logger.info(
                        "underperformance event closed: turbine %s at %s%s",
                        turbine_id,
                        action.end_time.isoformat(),
                        " (stale: no assessable bins)" if action.stale else "",
                    )
                    event_id = None

        repo.mark_bins(connection, updates)
        result.bins = len(pending)
        result.events_to_diagnose = list(diagnose)
    return result

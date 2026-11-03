"""Diagnosis job: DB adapter around app.diagnostics (Celery-free, testable).

One transaction: lock the turbine (same advisory key as the analysis, so analysis
and diagnosis of a turbine never run in parallel), load the event's diagnosis
window and the 7-day trend history, run the pure engine and replace the event's
DiagnosticLog rows (B8). If the result equals the stored rows nothing is written,
so repeated runs are no-ops.
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import Engine

from app.core.config import Settings
from app.diagnostics.engine import Finding, diagnose
from app.diagnostics.rules import DiagnosisConfig
from app.repositories import analysis as analysis_repo
from app.repositories import diagnostics as repo
from app.tasks.analysis import lock_turbine

logger = logging.getLogger(__name__)


@dataclass
class DiagnosisOutcome:
    changed: bool = False
    findings: list[Finding] = field(default_factory=list)


def diagnosis_config(settings: Settings) -> DiagnosisConfig:
    return DiagnosisConfig(
        min_bins=settings.diagnosis_min_bins,
        yaw_median_deg=settings.diag_yaw_median_deg,
        yaw_max_std_deg=settings.diag_yaw_max_std_deg,
        expected_pitch_below_rated_deg=settings.expected_pitch_below_rated_deg,
        pitch_tolerance_deg=settings.diag_pitch_tolerance_deg,
        gen_temp_max_c=settings.diag_gen_temp_max_c,
        soiling_min_pct=settings.diag_soiling_min_pct,
        soiling_max_pct=settings.diag_soiling_max_pct,
        soiling_trend_pct_per_day=settings.diag_soiling_trend_pct_per_day,
        soiling_history_days=settings.diag_soiling_history_days,
        fallback_confidence=settings.diag_fallback_confidence,
    )


def diagnose_event(engine: Engine, settings: Settings, event_id: uuid.UUID) -> DiagnosisOutcome:
    config = diagnosis_config(settings)
    with engine.begin() as connection:
        event = repo.event(connection, event_id)
        if event is None:
            return DiagnosisOutcome()
        lock_turbine(connection, event.turbine_id)

        size = max(settings.analysis_window_bins, settings.diagnosis_min_bins)
        window = repo.event_window(
            connection, event.turbine_id, event.start_time, event.end_time, size
        )
        if not window:
            return DiagnosisOutcome()
        window_end = window[-1].timestamp + timedelta(seconds=settings.bin_size_s)
        history_span = timedelta(days=config.soiling_history_days)
        history = repo.trend_history(
            connection, event.turbine_id, window_end - history_span, window_end
        )
        first = repo.first_bin(connection, event.turbine_id)
        span_days = (window_end - first) / timedelta(days=1) if first else 0.0
        curve = analysis_repo.reference_curve(connection, event.turbine_id)

        findings = diagnose(window, history, span_days, curve.rated_wind_ms, config)
        new = [(f.root_cause, f.confidence, f.details) for f in findings]
        if repo.current(connection, event_id) == sorted(new, key=lambda r: (-r[1], r[0])):
            return DiagnosisOutcome(changed=False, findings=findings)
        repo.replace(connection, event_id, findings)
    logger.info(
        "event %s diagnosed: %s",
        event_id,
        "; ".join(f"{f.root_cause} ({f.confidence:.2f})" for f in findings),
    )
    return DiagnosisOutcome(changed=True, findings=findings)

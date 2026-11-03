"""Diagnostic engine (SPEC §5.3): runs all rules, returns findings by confidence. Pure."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.diagnostics import texts
from app.diagnostics.rules import (
    DiagnosisBin,
    DiagnosisConfig,
    RuleStatus,
    TrendPoint,
    mean_deviation,
    rule_pitch,
    rule_soiling,
    rule_temperature,
    rule_yaw,
)


@dataclass(frozen=True)
class Finding:
    rule: str  # R1..R4 or FALLBACK
    root_cause: str
    confidence: float
    details: str


def diagnose(
    window: Sequence[DiagnosisBin],
    history: Sequence[TrendPoint],
    history_span_days: float,
    rated_wind_ms: float,
    config: DiagnosisConfig,
) -> list[Finding]:
    """One finding per triggered rule (descending confidence), else the fallback."""
    direct = [
        rule_yaw(window, config),
        rule_pitch(window, rated_wind_ms, config),
        rule_temperature(window, config),
    ]
    others = any(r.status is RuleStatus.TRIGGERED for r in direct)
    results = [*direct, rule_soiling(window, history, history_span_days, others, config)]

    findings = [
        Finding(r.rule, r.root_cause, r.confidence, r.details)
        for r in results
        if r.status is RuleStatus.TRIGGERED
    ]
    if findings:
        return sorted(findings, key=lambda f: (-f.confidence, f.rule))
    details = texts.fallback(
        [r.summary for r in results],
        len(window),
        texts.power_sentence(mean_deviation(window)),
    )
    return [Finding("FALLBACK", texts.ROOT_CAUSES["FALLBACK"], config.fallback_confidence, details)]

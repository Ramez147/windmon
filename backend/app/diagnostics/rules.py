"""Diagnostic rules R1-R4 (SPEC §5.3). Pure: every rule is its own function.

Each rule returns a RuleResult with status triggered / not triggered / not
assessable, a confidence and German evidence. Rules never look at each other's
results, except R4, which by definition needs R1-R3 to be inconspicuous and
therefore receives one boolean.

Confidence (documented formula, no randomness, no model):
    confidence = BASE + W_EXCESS * clamp(excess, 0, 1) + W_SUPPORT * clamp(support, 0, 1)
- excess:  how far the indicator exceeds its threshold, relative to a scale
           (R1: (median - limit) / limit, R2: (mean - limit) / tolerance,
            R3: (mean - limit) / limit, R4: (slope - limit) / limit)
- support: share of bins that individually exceed the threshold
So a just-triggered rule starts at 0.4 and reaches 1.0 when the indicator is
twice as far beyond its threshold (one scale) and every bin supports it.
The fallback has a fixed, lower confidence (DIAG_FALLBACK_CONFIDENCE, 0.2).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from statistics import fmean, linear_regression, median, stdev

from app.diagnostics import texts

BASE = 0.4
W_EXCESS = 0.4
W_SUPPORT = 0.2


class RuleStatus(StrEnum):
    TRIGGERED = "triggered"
    NOT_TRIGGERED = "not_triggered"
    NOT_ASSESSABLE = "not_assessable"


@dataclass(frozen=True)
class DiagnosisConfig:
    min_bins: int
    yaw_median_deg: float
    yaw_max_std_deg: float
    expected_pitch_below_rated_deg: float
    pitch_tolerance_deg: float
    gen_temp_max_c: float
    soiling_min_pct: float
    soiling_max_pct: float
    soiling_trend_pct_per_day: float
    soiling_history_days: float
    fallback_confidence: float


@dataclass(frozen=True)
class DiagnosisBin:
    timestamp: datetime
    wind_speed_ms: float
    deviation_pct: float | None
    pitch_angle_deg: float
    generator_temp_c: float
    yaw_error_deg: float


@dataclass(frozen=True)
class TrendPoint:
    timestamp: datetime
    deviation_pct: float


@dataclass(frozen=True)
class RuleResult:
    rule: str
    status: RuleStatus
    confidence: float
    details: str  # full German sentence(s); for non-triggered rules: unused
    summary: str  # short German phrase for the fallback text

    @property
    def root_cause(self) -> str:
        return texts.ROOT_CAUSES[self.rule]


def confidence(excess: float, support: float) -> float:
    value = BASE + W_EXCESS * min(max(excess, 0.0), 1.0) + W_SUPPORT * min(max(support, 0.0), 1.0)
    return round(min(max(value, 0.0), 1.0), 4)


def mean_deviation(window: Sequence[DiagnosisBin]) -> float | None:
    values = [b.deviation_pct for b in window if b.deviation_pct is not None]
    return fmean(values) if values else None


def _not(rule: str, status: RuleStatus, summary: str) -> RuleResult:
    return RuleResult(rule, status, 0.0, "", summary)


def _too_few(rule: str, what: str, have: int, need: int) -> RuleResult:
    reason = f"{have} von {need} Messintervallen"
    return _not(rule, RuleStatus.NOT_ASSESSABLE, texts.summary_not_assessable(what, reason))


def rule_yaw(window: Sequence[DiagnosisBin], config: DiagnosisConfig) -> RuleResult:
    """R1: median |yaw| > limit AND scatter of the bin means < max (systematic)."""
    if len(window) < config.min_bins:
        return _too_few("R1", "Yaw", len(window), config.min_bins)
    magnitudes = [abs(b.yaw_error_deg) for b in window]
    level = median(magnitudes)
    spread = stdev(b.yaw_error_deg for b in window)
    limit = config.yaw_median_deg
    if not (level > limit and spread < config.yaw_max_std_deg):
        summary = texts.summary_value(
            "Yaw-Fehler", f"{texts.fmt(level)}°", f"{texts.fmt_limit(limit)}°"
        )
        return _not("R1", RuleStatus.NOT_TRIGGERED, f"{summary}, Streuung {texts.fmt(spread)}°")
    support = sum(m > limit for m in magnitudes) / len(magnitudes)
    details = texts.yaw(
        level,
        limit,
        len(window),
        spread,
        config.yaw_max_std_deg,
        texts.power_sentence(mean_deviation(window)),
    )
    return RuleResult(
        "R1", RuleStatus.TRIGGERED, confidence((level - limit) / limit, support), details, ""
    )


def rule_pitch(
    window: Sequence[DiagnosisBin], rated_wind_ms: float, config: DiagnosisConfig
) -> RuleResult:
    """R2: mean pitch of bins below rated wind > expected + tolerance."""
    below = [b for b in window if b.wind_speed_ms < rated_wind_ms]
    if len(below) < config.min_bins:
        return _too_few("R2", "Pitch unterhalb Nennwind", len(below), config.min_bins)
    level = fmean(b.pitch_angle_deg for b in below)
    limit = config.expected_pitch_below_rated_deg + config.pitch_tolerance_deg
    if level <= limit:
        summary = texts.summary_value(
            "Pitch unterhalb Nennwind", f"{texts.fmt(level)}°", f"{texts.fmt_limit(limit)}°"
        )
        return _not("R2", RuleStatus.NOT_TRIGGERED, summary)
    support = sum(b.pitch_angle_deg > limit for b in below) / len(below)
    details = texts.pitch(
        level,
        config.expected_pitch_below_rated_deg,
        config.pitch_tolerance_deg,
        len(below),
        texts.power_sentence(mean_deviation(below)),
    )
    excess = (level - limit) / config.pitch_tolerance_deg
    return RuleResult("R2", RuleStatus.TRIGGERED, confidence(excess, support), details, "")


def rule_temperature(window: Sequence[DiagnosisBin], config: DiagnosisConfig) -> RuleResult:
    """R3: mean generator temperature > limit; the event itself is the power drop."""
    if len(window) < config.min_bins:
        return _too_few("R3", "Temperatur", len(window), config.min_bins)
    level = fmean(b.generator_temp_c for b in window)
    limit = config.gen_temp_max_c
    if level <= limit:
        summary = texts.summary_value(
            "Generatortemperatur", f"{texts.fmt(level)} °C", f"{texts.fmt_limit(limit)} °C"
        )
        return _not("R3", RuleStatus.NOT_TRIGGERED, summary)
    support = sum(b.generator_temp_c > limit for b in window) / len(window)
    details = texts.temperature(
        level, limit, len(window), texts.power_sentence(mean_deviation(window))
    )
    return RuleResult(
        "R3", RuleStatus.TRIGGERED, confidence((level - limit) / limit, support), details, ""
    )


def rule_soiling(
    window: Sequence[DiagnosisBin],
    history: Sequence[TrendPoint],
    history_span_days: float,
    others_triggered: bool,
    config: DiagnosisConfig,
) -> RuleResult:
    """R4: moderate deviation, rising 7-day trend, R1-R3 inconspicuous.

    The only rule that looks beyond the event window (7-day history).
    """
    need = config.soiling_history_days
    if history_span_days < need:
        reason = f"Historie {texts.fmt(history_span_days)} von {texts.fmt_limit(need)} Tagen"
        return _not("R4", RuleStatus.NOT_ASSESSABLE, texts.summary_not_assessable("Trend", reason))
    if others_triggered:
        return _not("R4", RuleStatus.NOT_TRIGGERED, "Trend durch andere Ursache erklärt")
    current = mean_deviation(window)
    if current is None or len(history) < 2:
        return _not("R4", RuleStatus.NOT_ASSESSABLE, "Trend nicht bewertbar: zu wenige Werte")

    origin = history[0].timestamp
    days = [(p.timestamp - origin) / timedelta(days=1) for p in history]
    slope = linear_regression(days, [p.deviation_pct for p in history]).slope
    limit = config.soiling_trend_pct_per_day
    low, high = config.soiling_min_pct, config.soiling_max_pct
    if not (low <= current <= high and slope > limit):
        summary = (
            f"Trend {texts.fmt(slope)} % pro Tag (Schwelle {texts.fmt_limit(limit)}), "
            f"Abweichung {texts.fmt(current)} % (Bereich {texts.fmt_limit(low)}–"
            f"{texts.fmt_limit(high)} %)"
        )
        return _not("R4", RuleStatus.NOT_TRIGGERED, summary)
    in_range = [b for b in window if b.deviation_pct is not None and low <= b.deviation_pct <= high]
    support = len(in_range) / sum(b.deviation_pct is not None for b in window)
    details = texts.soiling(slope, limit, days[-1], len(history), current, low, high)
    return RuleResult(
        "R4", RuleStatus.TRIGGERED, confidence((slope - limit) / limit, support), details, ""
    )

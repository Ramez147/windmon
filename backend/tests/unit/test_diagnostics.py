"""Rule-based diagnostic engine (SPEC §5.3): pure rules, confidence, German texts."""

from datetime import UTC, datetime, timedelta

import pytest

from app.diagnostics.engine import Finding, diagnose
from app.diagnostics.rules import (
    DiagnosisBin,
    DiagnosisConfig,
    RuleStatus,
    TrendPoint,
    confidence,
    rule_pitch,
    rule_soiling,
    rule_temperature,
    rule_yaw,
)
from app.diagnostics.texts import ROOT_CAUSES, fmt

CONFIG = DiagnosisConfig(
    min_bins=3,
    yaw_median_deg=8.0,
    yaw_max_std_deg=3.0,
    expected_pitch_below_rated_deg=0.0,
    pitch_tolerance_deg=5.0,
    gen_temp_max_c=95.0,
    soiling_min_pct=12.0,
    soiling_max_pct=25.0,
    soiling_trend_pct_per_day=0.5,
    soiling_history_days=7.0,
    fallback_confidence=0.2,
)
RATED_WIND = 12.0
T0 = datetime(2026, 11, 1, tzinfo=UTC)
STEP = timedelta(minutes=10)


def bins(
    n: int = 6,
    yaw: float | list[float] = 0.5,
    pitch: float = 0.2,
    temp: float = 60.0,
    wind: float = 8.0,
    dev: float = 17.0,
) -> list[DiagnosisBin]:
    yaws = yaw if isinstance(yaw, list) else [yaw] * n
    return [
        DiagnosisBin(
            timestamp=T0 + i * STEP,
            wind_speed_ms=wind,
            deviation_pct=dev,
            pitch_angle_deg=pitch,
            generator_temp_c=temp,
            yaw_error_deg=yaws[i],
        )
        for i in range(len(yaws))
    ]


def trend(days: float = 8.0, slope: float = 1.875, start: float = 0.0) -> list[TrendPoint]:
    """One assessable bin per hour with a linear deviation trend."""
    hours = int(days * 24)
    return [
        TrendPoint(T0 - timedelta(hours=hours - h), start + slope * h / 24)
        for h in range(hours + 1)
    ]


def run(
    window: list[DiagnosisBin], history: list[TrendPoint] | None = None, span_days: float = 8.0
) -> list[Finding]:
    return diagnose(window, history or [], span_days, RATED_WIND, CONFIG)


# --- R1 yaw ------------------------------------------------------------------


def test_systematic_yaw_of_nine_degrees_triggers_r1_with_text() -> None:
    result = rule_yaw(bins(yaw=[9.0, 9.2, 8.9, 9.1, 9.0, 9.3]), CONFIG)

    assert result.status is RuleStatus.TRIGGERED
    assert 0 < result.confidence <= 1
    assert result.root_cause == "Fehlausrichtung der Gondel (Yaw-Error)"
    assert "Mittlerer Yaw-Fehler 9,1° (Schwelle 8°) über 6 Messintervalle" in result.details
    assert "Streuung 0,1°" in result.details
    assert "Ist-Leistung im Mittel 17 % unter Soll-Kennlinie" in result.details


def test_yaw_of_seven_degrees_does_not_trigger() -> None:
    assert rule_yaw(bins(yaw=7.0), CONFIG).status is RuleStatus.NOT_TRIGGERED


def test_yaw_exactly_at_threshold_does_not_trigger() -> None:
    assert rule_yaw(bins(yaw=8.0), CONFIG).status is RuleStatus.NOT_TRIGGERED


def test_high_scatter_is_random_not_systematic() -> None:
    result = rule_yaw(bins(yaw=[15.0, -12.0, 14.0, -13.0, 16.0, -11.0]), CONFIG)

    assert result.status is RuleStatus.NOT_TRIGGERED


def test_negative_systematic_yaw_counts_by_magnitude() -> None:
    assert rule_yaw(bins(yaw=-20.0), CONFIG).status is RuleStatus.TRIGGERED


def test_r1_needs_three_bins() -> None:
    assert rule_yaw(bins(n=2, yaw=20.0), CONFIG).status is RuleStatus.NOT_ASSESSABLE


# --- R2 pitch, R3 temperature --------------------------------------------------


def test_pitch_above_expected_plus_tolerance_below_rated_wind_triggers_r2() -> None:
    result = rule_pitch(bins(pitch=8.0), RATED_WIND, CONFIG)

    assert result.status is RuleStatus.TRIGGERED
    assert result.root_cause == "Pitch-Fehlstellung"
    assert "8,0°" in result.details and "unterhalb Nennwind" in result.details


def test_pitch_ignores_bins_above_rated_wind() -> None:
    result = rule_pitch(bins(pitch=12.0, wind=14.0), RATED_WIND, CONFIG)

    assert result.status is RuleStatus.NOT_ASSESSABLE


def test_pitch_at_tolerance_does_not_trigger() -> None:
    assert rule_pitch(bins(pitch=5.0), RATED_WIND, CONFIG).status is RuleStatus.NOT_TRIGGERED


def test_hot_generator_triggers_r3() -> None:
    result = rule_temperature(bins(temp=101.0), CONFIG)

    assert result.status is RuleStatus.TRIGGERED
    assert "101,0 °C (Schwelle 95 °C)" in result.details


def test_temperature_at_threshold_does_not_trigger() -> None:
    assert rule_temperature(bins(temp=95.0), CONFIG).status is RuleStatus.NOT_TRIGGERED


# --- R4 soiling ----------------------------------------------------------------


def test_rising_moderate_deviation_without_other_causes_triggers_r4() -> None:
    result = rule_soiling(bins(dev=15.0), trend(), 8.0, others_triggered=False, config=CONFIG)

    assert result.status is RuleStatus.TRIGGERED
    assert result.root_cause == "Verschmutzung / Rotorblatt-Ineffizienz"
    assert "1,9 % pro Tag (Schwelle 0,5 % pro Tag" in result.details


def test_r4_with_short_history_is_not_assessable() -> None:
    result = rule_soiling(bins(dev=15.0), trend(days=6), 6.0, others_triggered=False, config=CONFIG)

    assert result.status is RuleStatus.NOT_ASSESSABLE


def test_r4_suppressed_when_another_rule_triggers() -> None:
    result = rule_soiling(bins(dev=15.0), trend(), 8.0, others_triggered=True, config=CONFIG)

    assert result.status is RuleStatus.NOT_TRIGGERED


def test_r4_needs_moderate_deviation() -> None:
    assert (
        rule_soiling(bins(dev=30.0), trend(), 8.0, others_triggered=False, config=CONFIG).status
        is RuleStatus.NOT_TRIGGERED
    )


def test_r4_needs_rising_trend() -> None:
    flat = trend(slope=0.2, start=14.0)

    assert (
        rule_soiling(bins(dev=15.0), flat, 8.0, others_triggered=False, config=CONFIG).status
        is RuleStatus.NOT_TRIGGERED
    )


# --- engine ----------------------------------------------------------------------


def test_fallback_when_no_rule_triggers() -> None:
    [finding] = run(bins(), span_days=3.0)

    assert finding.root_cause == "Unklare Ursache – manuelle Prüfung empfohlen"
    assert finding.confidence == 0.2
    assert "Manuelle Prüfung empfohlen" in finding.details
    assert "Historie 3,0 von 7 Tagen" in finding.details


def test_yaw_suppresses_soiling_and_wins() -> None:
    findings = run(bins(yaw=20.0, dev=15.0), trend())

    assert [f.root_cause for f in findings] == [ROOT_CAUSES["R1"]]


def test_several_rules_give_several_entries_sorted_by_confidence() -> None:
    findings = run(bins(yaw=20.0, pitch=7.0, temp=96.0))

    assert {f.rule for f in findings} == {"R1", "R2", "R3"}
    confidences = [f.confidence for f in findings]
    assert confidences == sorted(confidences, reverse=True)


def test_rules_do_not_influence_each_other() -> None:
    alone = rule_yaw(bins(yaw=20.0), CONFIG)
    together = next(f for f in run(bins(yaw=20.0, pitch=7.0, temp=96.0)) if f.rule == "R1")

    assert together.confidence == alone.confidence
    assert together.details == alone.details


def test_overperformance_is_described_as_above_curve() -> None:
    result = rule_temperature(bins(temp=99.0, dev=-3.0), CONFIG)

    assert "Ist-Leistung im Mittel 3 % über Soll-Kennlinie" in result.details


# --- confidence --------------------------------------------------------------------


@pytest.mark.parametrize("excess", [-1.0, 0.0, 0.3, 1.0, 5.0])
@pytest.mark.parametrize("support", [0.0, 0.5, 1.0])
def test_confidence_stays_in_unit_interval(excess: float, support: float) -> None:
    assert 0.0 <= confidence(excess, support) <= 1.0


def test_confidence_is_monotonic_in_exceedance() -> None:
    values = [confidence(e / 10, 1.0) for e in range(0, 15)]

    assert values == sorted(values)
    assert values[0] < values[-1]


def test_larger_yaw_gives_higher_confidence() -> None:
    small = rule_yaw(bins(yaw=10.0), CONFIG).confidence
    large = rule_yaw(bins(yaw=20.0), CONFIG).confidence

    assert large > small


def test_german_number_format() -> None:
    assert fmt(20.06) == "20,1"
    assert fmt(17.4, 0) == "17"

"""Turbine insights for the cockpit (SPEC §6 `/turbines/{id}/insights`, M11). Pure."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.analysis.insights import (
    ComponentStatus,
    InsightBin,
    InsightConfig,
    TimeCategory,
    categorize,
    turbine_insights,
)
from app.analysis.power_curve import ReferenceCurve
from app.core.enums import FilterReason, StatusFlag

CURVE = ReferenceCurve(
    wind_speeds=(3.0, 8.0, 12.0),
    powers=(0.0, 1000.0, 2000.0),
    rated_power_kw=2000.0,
    cut_in_speed_ms=3.0,
)
CONFIG = InsightConfig(
    bin_size_s=600,
    deviation_threshold_pct=12.0,
    cut_out_speed_ms=25.0,
    warn_generator_c=95.0,
    warn_main_bearing_c=60.0,
    warn_gearbox_oil_c=70.0,
)
T0 = datetime(2026, 11, 3, 0, 0, tzinfo=UTC)
H = 600 / 3600


def make(minutes: int = 0, **changes: object) -> InsightBin:
    base = InsightBin(
        timestamp=T0 + timedelta(minutes=minutes),
        wind_speed_ms=8.0,
        active_power_kw=1000.0,
        status_flag=StatusFlag.OPERATING,
        is_valid=True,
        filter_reason=None,
        deviation_pct=0.0,
        rotor_speed_rpm=12.0,
        generator_temp_c=60.0,
        main_bearing_temp_c=35.0,
        gearbox_oil_temp_c=55.0,
        ambient_temp_c=10.0,
    )
    return replace(base, **changes)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "category"),
    [
        ({}, TimeCategory.FULL_PERFORMANCE),
        ({"deviation_pct": 12.5}, TimeCategory.PARTIAL_PERFORMANCE),
        ({"deviation_pct": 12.0}, TimeCategory.FULL_PERFORMANCE),
        ({"deviation_pct": 30.0, "is_valid": False}, TimeCategory.FULL_PERFORMANCE),
        ({"is_valid": False, "filter_reason": FilterReason.LOW_WIND}, TimeCategory.OUT_OF_SPEC),
        (
            {"status_flag": StatusFlag.STOPPED, "filter_reason": FilterReason.STORM},
            TimeCategory.OUT_OF_SPEC,
        ),
        ({"status_flag": StatusFlag.STOPPED, "wind_speed_ms": 26.0}, TimeCategory.OUT_OF_SPEC),
        ({"status_flag": StatusFlag.STOPPED}, TimeCategory.OTHER_STOP),
        ({"status_flag": StatusFlag.FAULT}, TimeCategory.FORCED_OUTAGE),
        ({"status_flag": StatusFlag.MAINTENANCE}, TimeCategory.PLANNED_MAINTENANCE),
        ({"status_flag": StatusFlag.CURTAILED}, TimeCategory.CURTAILMENT),
    ],
)
def test_categorize(changes: dict[str, object], category: TimeCategory) -> None:
    assert categorize(make(**changes), CONFIG) is category  # type: ignore[arg-type]


def test_time_categories_availability_and_energy() -> None:
    bins = [
        make(0),
        make(10, deviation_pct=20.0, active_power_kw=800.0),
        make(20, status_flag=StatusFlag.FAULT, active_power_kw=0.0),
        make(30, status_flag=StatusFlag.MAINTENANCE, active_power_kw=0.0),
    ]
    result = turbine_insights(bins, CURVE, CONFIG, open_event_rules=())

    hours = {c.category: c.hours for c in result.time_categories}
    assert hours[TimeCategory.FULL_PERFORMANCE] == pytest.approx(H)
    assert hours[TimeCategory.FORCED_OUTAGE] == pytest.approx(H)
    assert TimeCategory.CURTAILMENT not in hours  # zero categories are left out
    assert result.availability_pct == pytest.approx(50.0)
    assert result.energy_kwh == pytest.approx(1800 * H)


def test_losses_by_cause_sorted_descending() -> None:
    bins = [
        make(0, status_flag=StatusFlag.FAULT, active_power_kw=0.0),  # 1000 kW lost
        make(10, status_flag=StatusFlag.FAULT, active_power_kw=0.0),
        make(20, status_flag=StatusFlag.MAINTENANCE, active_power_kw=0.0, wind_speed_ms=12.0),
        make(30, deviation_pct=20.0, active_power_kw=800.0),  # 200 kW lost
        make(40, deviation_pct=5.0, active_power_kw=950.0),  # below threshold: no loss
        make(50, status_flag=StatusFlag.STOPPED, wind_speed_ms=28.0, active_power_kw=0.0),
    ]
    result = turbine_insights(bins, CURVE, CONFIG, open_event_rules=())

    assert [(loss.cause, round(loss.kwh, 3)) for loss in result.losses] == [
        ("forced_outage", round(2000 * H, 3)),
        ("planned_maintenance", round(2000 * H, 3)),
        ("underperformance", round(200 * H, 3)),
    ]


def test_daily_temperatures_and_underperformance_hours() -> None:
    bins = [
        make(0, gearbox_oil_temp_c=50.0, deviation_pct=20.0),
        make(10, gearbox_oil_temp_c=60.0, main_bearing_temp_c=None),
        make(24 * 60, gearbox_oil_temp_c=70.0),
    ]
    result = turbine_insights(bins, CURVE, CONFIG, open_event_rules=())

    first, second = result.daily
    assert first.day.isoformat() == "2026-11-03"
    assert first.gearbox_oil_mean_c == pytest.approx(55.0)
    assert first.gearbox_oil_max_c == pytest.approx(60.0)
    assert first.main_bearing_mean_c == pytest.approx(35.0)
    assert first.underperformance_h == pytest.approx(H)
    assert second.underperformance_h == 0
    assert second.energy_kwh == pytest.approx(1000 * H)


def test_heatmap_share_per_day_and_hour() -> None:
    bins = [
        make(0, deviation_pct=20.0),
        make(10, deviation_pct=1.0),
        make(20, deviation_pct=None, is_valid=False),
        make(60 + 5, deviation_pct=None, is_valid=False),
    ]
    result = turbine_insights(bins, CURVE, CONFIG, open_event_rules=())

    cells = {(c.day.isoformat(), c.hour): c.share_pct for c in result.heatmap}
    assert cells[("2026-11-03", 0)] == pytest.approx(50.0)
    assert cells[("2026-11-03", 1)] is None


def test_latest_bin() -> None:
    bins = [make(0), make(10, active_power_kw=1500.0)]
    result = turbine_insights(bins, CURVE, CONFIG, open_event_rules=())
    assert result.latest is not None
    assert result.latest.active_power_kw == 1500.0


def test_components_ok_warning_critical_unknown() -> None:
    old_hot = make(0, gearbox_oil_temp_c=90.0)  # older than 24 h before the newest bin
    recent = [
        make(25 * 60, main_bearing_temp_c=61.0),
        make(25 * 60 + 10, generator_temp_c=70.0, gearbox_oil_temp_c=69.0),
    ]
    result = turbine_insights([old_hot, *recent], CURVE, CONFIG, open_event_rules=("R1",))

    status = {c.component: c.status for c in result.components}
    assert status["gearbox"] is ComponentStatus.OK
    assert status["main_bearing"] is ComponentStatus.WARNING
    assert status["yaw"] is ComponentStatus.CRITICAL
    assert status["generator"] is ComponentStatus.OK
    assert status["pitch"] is ComponentStatus.OK
    reason = next(c.reason for c in result.components if c.component == "main_bearing")
    assert "61,0 °C" in reason and "60 °C" in reason


def test_component_without_values_is_unknown() -> None:
    bins = [make(0, gearbox_oil_temp_c=None)]
    result = turbine_insights(bins, CURVE, CONFIG, open_event_rules=())
    status = {c.component: c.status for c in result.components}
    assert status["gearbox"] is ComponentStatus.UNKNOWN


def test_no_bins() -> None:
    result = turbine_insights([], CURVE, CONFIG, open_event_rules=("R2",))
    assert result.latest is None
    assert result.availability_pct is None
    assert result.daily == [] and result.heatmap == [] and result.losses == []
    status = {c.component: c.status for c in result.components}
    assert status["pitch"] is ComponentStatus.CRITICAL
    assert status["gearbox"] is ComponentStatus.UNKNOWN

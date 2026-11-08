"""Daily park statistics per turbine (SPEC §6 `/park/daily`, M10). Pure."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.analysis.park import BinSample, daily_stats
from app.analysis.power_curve import ReferenceCurve
from app.core.enums import StatusFlag

CURVE = ReferenceCurve(
    wind_speeds=(0.0, 3.0, 12.0),
    powers=(0.0, 0.0, 1800.0),
    rated_power_kw=1800.0,
    cut_in_speed_ms=3.0,
)
DAY = datetime(2026, 11, 2, tzinfo=UTC)
BIN_S = 600  # 1/6 h


def b(
    minutes: int,
    *,
    wind: float = 7.5,
    power: float = 600.0,
    status: StatusFlag = StatusFlag.OPERATING,
    valid: bool = True,
    deviation: float | None = 20.0,
) -> BinSample:
    return BinSample(
        timestamp=DAY + timedelta(minutes=minutes),
        wind_speed_ms=wind,
        active_power_kw=power,
        status_flag=status,
        is_valid=valid,
        deviation_pct=deviation,
    )


def test_one_day_energy_availability_and_loss() -> None:
    # expected at 7.5 m/s = 900 kW
    bins = [
        b(0),
        b(10, deviation=10.0),
        b(20, wind=27.0, power=0.0, status=StatusFlag.STOPPED, valid=False, deviation=None),
    ]

    [day] = daily_stats(bins, CURVE, BIN_S)

    assert day.day == date(2026, 11, 2)
    assert (day.bins, day.operating_bins, day.valid_bins) == (3, 2, 2)
    assert day.availability_pct == pytest.approx(200 / 3)
    assert day.energy_kwh == pytest.approx(1200 / 6)
    assert day.expected_kwh == pytest.approx(1800 / 6)
    assert day.actual_valid_kwh == pytest.approx(1200 / 6)
    assert day.lost_kwh == pytest.approx(600 / 6)
    assert day.mean_deviation_pct == pytest.approx(15.0)


def test_days_are_split_on_utc_midnight_and_sorted() -> None:
    bins = [b(24 * 60 + 5), b(-10), b(0)]

    days = daily_stats(bins, CURVE, BIN_S)

    assert [d.day for d in days] == [date(2026, 11, 1), date(2026, 11, 2), date(2026, 11, 3)]
    assert [d.bins for d in days] == [1, 1, 1]


def test_day_without_assessable_bins_has_no_mean_deviation() -> None:
    [day] = daily_stats([b(0, deviation=None)], CURVE, BIN_S)

    assert day.mean_deviation_pct is None
    assert day.expected_kwh == pytest.approx(900 / 6)


def test_invalid_bins_count_for_energy_but_not_for_expected() -> None:
    [day] = daily_stats([b(0, wind=2.0, power=50.0, valid=False, deviation=None)], CURVE, BIN_S)

    assert day.energy_kwh == pytest.approx(50 / 6)
    assert (day.expected_kwh, day.actual_valid_kwh, day.lost_kwh) == (0.0, 0.0, 0.0)


def test_no_bins_no_days() -> None:
    assert daily_stats([], CURVE, BIN_S) == []

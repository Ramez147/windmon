"""Daily statistics per turbine for the park comparison (SPEC §6 `/park/daily`, M10). Pure."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from statistics import fmean

from app.analysis.power_curve import ReferenceCurve
from app.core.enums import StatusFlag


@dataclass(frozen=True)
class BinSample:
    timestamp: datetime
    wind_speed_ms: float
    active_power_kw: float
    status_flag: StatusFlag
    is_valid: bool
    deviation_pct: float | None


@dataclass(frozen=True)
class DailyStats:
    day: date
    bins: int
    operating_bins: int
    valid_bins: int
    availability_pct: float
    energy_kwh: float
    expected_kwh: float
    actual_valid_kwh: float
    lost_kwh: float
    mean_deviation_pct: float | None


def _day(bins: Sequence[BinSample], day: date, curve: ReferenceCurve, hours: float) -> DailyStats:
    valid = [b for b in bins if b.is_valid]
    operating = sum(b.status_flag == StatusFlag.OPERATING for b in bins)
    expected = sum(curve.expected_power(b.wind_speed_ms) for b in valid) * hours
    actual_valid = sum(b.active_power_kw for b in valid) * hours
    deviations = [b.deviation_pct for b in valid if b.deviation_pct is not None]
    return DailyStats(
        day=day,
        bins=len(bins),
        operating_bins=operating,
        valid_bins=len(valid),
        availability_pct=operating / len(bins) * 100,
        energy_kwh=sum(b.active_power_kw for b in bins) * hours,
        expected_kwh=expected,
        actual_valid_kwh=actual_valid,
        lost_kwh=expected - actual_valid,
        mean_deviation_pct=fmean(deviations) if deviations else None,
    )


def daily_stats(
    bins: Sequence[BinSample], curve: ReferenceCurve, bin_size_s: int
) -> list[DailyStats]:
    """One entry per UTC day that has bins, ascending.

    Energy over all bins; expected/actual/lost energy over valid bins only, so storm,
    low wind and status phases do not count as loss (same view as the analyzer).
    """
    hours = bin_size_s / 3600
    by_day: dict[date, list[BinSample]] = {}
    for b in bins:
        by_day.setdefault(b.timestamp.astimezone(UTC).date(), []).append(b)
    return [_day(by_day[day], day, curve, hours) for day in sorted(by_day)]

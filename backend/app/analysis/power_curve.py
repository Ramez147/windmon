"""Reference power curve and relative deviation (SPEC §5.2). Pure."""

import bisect
from dataclasses import dataclass


@dataclass(frozen=True)
class ReferenceCurve:
    wind_speeds: tuple[float, ...]
    powers: tuple[float, ...]
    rated_power_kw: float
    cut_in_speed_ms: float

    @property
    def rated_wind_ms(self) -> float:
        """Lowest support point at which the curve reaches rated power."""
        return next(
            (
                w
                for w, p in zip(self.wind_speeds, self.powers, strict=True)
                if p >= self.rated_power_kw
            ),
            self.wind_speeds[-1],
        )

    def expected_power(self, wind_speed_ms: float) -> float:
        """Linear interpolation; 0 below cut-in, rated power beyond the last point."""
        if wind_speed_ms < self.cut_in_speed_ms:
            return 0.0
        if wind_speed_ms >= self.wind_speeds[-1]:
            return self.rated_power_kw
        if wind_speed_ms <= self.wind_speeds[0]:
            return self.powers[0]
        i = bisect.bisect_right(self.wind_speeds, wind_speed_ms)
        x0, x1 = self.wind_speeds[i - 1], self.wind_speeds[i]
        y0, y1 = self.powers[i - 1], self.powers[i]
        return y0 + (y1 - y0) * (wind_speed_ms - x0) / (x1 - x0)


def deviation_pct(
    expected_kw: float, actual_kw: float, rated_power_kw: float, min_expected_power_pct: float
) -> float | None:
    """(P_soll - P_ist) / P_soll * 100, or None if P_soll is below the minimum share
    of rated power (the bin is then "not assessable")."""
    if expected_kw < rated_power_kw * min_expected_power_pct / 100:
        return None
    return (expected_kw - actual_kw) / expected_kw * 100

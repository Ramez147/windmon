"""Reads turbines and the reference power curve from db/seed (shared with the backend)."""

import bisect
import csv
import io
import json
import uuid
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PowerCurve:
    wind_speeds: tuple[float, ...]
    powers: tuple[float, ...]

    def power_at(self, wind_speed_ms: float) -> float:
        """Linear interpolation; constant last value above the last point, 0 below the first."""
        if wind_speed_ms <= self.wind_speeds[0]:
            return self.powers[0]
        if wind_speed_ms >= self.wind_speeds[-1]:
            return self.powers[-1]
        i = bisect.bisect_right(self.wind_speeds, wind_speed_ms)
        x0, x1 = self.wind_speeds[i - 1], self.wind_speeds[i]
        y0, y1 = self.powers[i - 1], self.powers[i]
        return y0 + (y1 - y0) * (wind_speed_ms - x0) / (x1 - x0)

    @property
    def rated_wind_ms(self) -> float:
        """Lowest wind speed at which the curve reaches its maximum."""
        peak = max(self.powers)
        return next(w for w, p in zip(self.wind_speeds, self.powers, strict=True) if p == peak)


@dataclass(frozen=True)
class TurbineSpec:
    id: uuid.UUID
    name: str
    cut_in_speed_ms: float
    cut_out_speed_ms: float
    rated_power_kw: float
    curve: PowerCurve


def parse_curve(text: str) -> PowerCurve:
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    rows = list(csv.DictReader(io.StringIO("\n".join(lines))))
    return PowerCurve(
        wind_speeds=tuple(float(r["wind_speed_ms"]) for r in rows),
        powers=tuple(float(r["power_kw"]) for r in rows),
    )


def load_turbines(seed_dir: Path, count: int) -> list[TurbineSpec]:
    data = json.loads((seed_dir / "turbines.json").read_text(encoding="utf-8"))["turbines"]
    # Beyond turbines.json: healthy copies of the first turbine with the same ids the
    # backend seed generates (backend/app/seed/parsing.py, extend_turbines)
    for n in range(len(data) + 1, count + 1):
        data.append({**data[0], "id": f"00000000-0000-4000-8000-{n:012d}", "name": f"T{n}"})
    curves: dict[str, PowerCurve] = {}
    turbines = []
    for entry in data[:count]:
        name = entry["power_curve"]
        if name not in curves:
            curves[name] = parse_curve((seed_dir / name).read_text(encoding="utf-8"))
        turbines.append(
            TurbineSpec(
                id=uuid.UUID(entry["id"]),
                name=entry["name"],
                cut_in_speed_ms=float(entry["cut_in_speed_ms"]),
                cut_out_speed_ms=float(entry["cut_out_speed_ms"]),
                rated_power_kw=float(entry["rated_power_kw"]),
                curve=curves[name],
            )
        )
    return turbines

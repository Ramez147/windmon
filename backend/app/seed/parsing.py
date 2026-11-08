"""Pure parsing and consistency checks for seed data (no I/O).

Callers read the files and pass their text in; see `app.seed.loader`.
"""

import csv
import io
import itertools
import json
import uuid

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

CURVE_HEADER = ["wind_speed_ms", "power_kw"]


class SeedError(ValueError):
    """Seed data is malformed or inconsistent."""


class CurvePoint(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    wind_speed_ms: float = Field(ge=0, allow_inf_nan=False)
    power_kw: float = Field(ge=0, allow_inf_nan=False)


class TurbineSeed(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID
    name: str = Field(min_length=1)
    location: str = Field(min_length=1)
    cut_in_speed_ms: float = Field(ge=0, allow_inf_nan=False)
    cut_out_speed_ms: float = Field(gt=0, allow_inf_nan=False)
    rated_power_kw: float = Field(gt=0, allow_inf_nan=False)
    power_curve: str = Field(min_length=1)

    @model_validator(mode="after")
    def _cut_in_below_cut_out(self) -> "TurbineSeed":
        if self.cut_in_speed_ms >= self.cut_out_speed_ms:
            raise ValueError("cut_in_speed_ms must be below cut_out_speed_ms")
        return self


class _TurbinesFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: str | None = Field(default=None, alias="_comment")
    turbines: list[TurbineSeed]


def parse_power_curve(text: str) -> list[CurvePoint]:
    """Parse a power curve CSV (`#` lines are comments) into sorted, validated points."""
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    rows = list(csv.reader(io.StringIO("\n".join(lines))))
    if not rows or [cell.strip() for cell in rows[0]] != CURVE_HEADER:
        raise SeedError(f"power curve header must be {','.join(CURVE_HEADER)}")

    points: list[CurvePoint] = []
    for line_no, row in enumerate(rows[1:], start=2):
        if len(row) != len(CURVE_HEADER):
            raise SeedError(f"power curve row {line_no}: expected 2 columns, got {len(row)}")
        try:
            points.append(CurvePoint.model_validate(dict(zip(CURVE_HEADER, row, strict=True))))
        except ValidationError as exc:
            raise SeedError(f"power curve row {line_no}: {exc}") from exc

    check_curve_shape(points)
    return points


def check_curve_shape(points: list[CurvePoint]) -> None:
    """At least 2 points with strictly increasing wind speeds (seed and API, SPEC §3)."""
    if len(points) < 2:
        raise SeedError("power curve needs at least 2 points")
    for previous, current in itertools.pairwise(points):
        if current.wind_speed_ms <= previous.wind_speed_ms:
            raise SeedError("power curve wind speeds must be strictly increasing")


def check_curve_ends_at_rated(points: list[CurvePoint], rated_power_kw: float, name: str) -> None:
    """The curve must top out exactly at rated power at its last point.

    Above the last point the analyzer assumes constant rated power (SPEC §3), so the
    curve and `rated_power_kw` have to agree.
    """
    peak = max(point.power_kw for point in points)
    if peak != rated_power_kw or points[-1].power_kw != rated_power_kw:
        raise SeedError(
            f"power curve of turbine {name} must end at rated power "
            f"{rated_power_kw} kW (peak {peak} kW, last {points[-1].power_kw} kW)"
        )


def parse_turbines(text: str) -> list[TurbineSeed]:
    """Parse the turbines JSON file; ids and names must be unique."""
    try:
        turbines = _TurbinesFile.model_validate(json.loads(text)).turbines
    except (json.JSONDecodeError, ValidationError) as exc:
        raise SeedError(f"invalid turbines file: {exc}") from exc

    for attribute in ("id", "name"):
        values = [getattr(turbine, attribute) for turbine in turbines]
        if len(values) != len(set(values)):
            raise SeedError(f"duplicate turbine {attribute} in seed")
    return turbines


def check_curve_matches_turbine(curve: list[CurvePoint], turbine: TurbineSeed) -> None:
    """Seed variant of `check_curve_ends_at_rated`."""
    check_curve_ends_at_rated(curve, turbine.rated_power_kw, turbine.name)


def extend_turbines(turbines: list[TurbineSeed], count: int) -> list[TurbineSeed]:
    """Pad to `count` turbines with healthy copies of the first one (T5, T6, ...).

    Ids follow the seed pattern 00000000-0000-4000-8000-<n:012d>; the simulator
    generates the same ids (simulator/windsim/seed.py).
    """
    if count <= len(turbines):
        return turbines
    template = turbines[0]
    extra = [
        template.model_copy(
            update={
                "id": uuid.UUID(f"00000000-0000-4000-8000-{n:012d}"),
                "name": f"T{n}",
                "location": f"Demo-Windpark (simuliert), Standort {n}",
            }
        )
        for n in range(len(turbines) + 1, count + 1)
    ]
    return [*turbines, *extra]

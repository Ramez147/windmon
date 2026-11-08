"""Per-turbine insights for the cockpit (SPEC §6 `/turbines/{id}/insights`, M11). Pure.

Time categories follow IEC 61400-26-1 (time-based availability) as far as the SCADA
data allows; component states combine the open event's diagnosis with temperature
warning limits.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from statistics import fmean

from app.analysis.power_curve import ReferenceCurve
from app.core.enums import FilterReason, StatusFlag
from app.diagnostics.texts import fmt, fmt_limit


class TimeCategory(StrEnum):
    FULL_PERFORMANCE = "full_performance"
    PARTIAL_PERFORMANCE = "partial_performance"
    OUT_OF_SPEC = "out_of_environmental_spec"
    CURTAILMENT = "curtailment"
    PLANNED_MAINTENANCE = "planned_maintenance"
    FORCED_OUTAGE = "forced_outage"
    OTHER_STOP = "other_stop"


# Categories in which the turbine is technically available (SPEC §6)
AVAILABLE = frozenset(
    {
        TimeCategory.FULL_PERFORMANCE,
        TimeCategory.PARTIAL_PERFORMANCE,
        TimeCategory.OUT_OF_SPEC,
        TimeCategory.CURTAILMENT,
    }
)


class LossCause(StrEnum):
    FORCED_OUTAGE = "forced_outage"
    PLANNED_MAINTENANCE = "planned_maintenance"
    CURTAILMENT = "curtailment"
    OTHER_STOP = "other_stop"
    UNDERPERFORMANCE = "underperformance"


# Categories whose missing energy counts as loss
LOSS_CAUSES = {
    TimeCategory.FORCED_OUTAGE: LossCause.FORCED_OUTAGE,
    TimeCategory.PLANNED_MAINTENANCE: LossCause.PLANNED_MAINTENANCE,
    TimeCategory.CURTAILMENT: LossCause.CURTAILMENT,
    TimeCategory.OTHER_STOP: LossCause.OTHER_STOP,
    TimeCategory.PARTIAL_PERFORMANCE: LossCause.UNDERPERFORMANCE,
}


class ComponentStatus(StrEnum):
    OK = "ok"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class InsightConfig:
    bin_size_s: int
    deviation_threshold_pct: float
    cut_out_speed_ms: float
    warn_generator_c: float
    warn_main_bearing_c: float
    warn_gearbox_oil_c: float
    component_window_h: float = 24.0


@dataclass(frozen=True)
class InsightBin:
    timestamp: datetime
    wind_speed_ms: float
    active_power_kw: float
    status_flag: StatusFlag
    is_valid: bool
    filter_reason: FilterReason | None
    deviation_pct: float | None
    rotor_speed_rpm: float | None
    generator_temp_c: float
    main_bearing_temp_c: float | None
    gearbox_oil_temp_c: float | None
    ambient_temp_c: float | None


@dataclass(frozen=True)
class CategoryHours:
    category: TimeCategory
    hours: float


@dataclass(frozen=True)
class Loss:
    cause: LossCause
    kwh: float


@dataclass(frozen=True)
class DailyInsight:
    day: date
    energy_kwh: float
    underperformance_h: float
    generator_mean_c: float | None
    generator_max_c: float | None
    main_bearing_mean_c: float | None
    main_bearing_max_c: float | None
    gearbox_oil_mean_c: float | None
    gearbox_oil_max_c: float | None
    ambient_mean_c: float | None


@dataclass(frozen=True)
class HeatCell:
    day: date
    hour: int
    share_pct: float | None
    assessable_bins: int


@dataclass(frozen=True)
class Component:
    component: str
    status: ComponentStatus
    reason: str


@dataclass(frozen=True)
class Insights:
    latest: InsightBin | None
    energy_kwh: float
    availability_pct: float | None
    time_categories: list[CategoryHours]
    losses: list[Loss]
    daily: list[DailyInsight]
    heatmap: list[HeatCell]
    components: list[Component]


def _underperforming(b: InsightBin, config: InsightConfig) -> bool:
    return (
        b.is_valid
        and b.deviation_pct is not None
        and b.deviation_pct > config.deviation_threshold_pct
    )


def categorize(b: InsightBin, config: InsightConfig) -> TimeCategory:
    """One time category per bin, checked in SPEC order."""
    if b.status_flag == StatusFlag.FAULT:
        return TimeCategory.FORCED_OUTAGE
    if b.status_flag == StatusFlag.MAINTENANCE:
        return TimeCategory.PLANNED_MAINTENANCE
    if b.status_flag == StatusFlag.CURTAILED:
        return TimeCategory.CURTAILMENT
    if b.filter_reason in (FilterReason.STORM, FilterReason.LOW_WIND) or (
        b.status_flag == StatusFlag.STOPPED and b.wind_speed_ms > config.cut_out_speed_ms
    ):
        return TimeCategory.OUT_OF_SPEC
    if b.status_flag == StatusFlag.STOPPED:
        return TimeCategory.OTHER_STOP
    if _underperforming(b, config):
        return TimeCategory.PARTIAL_PERFORMANCE
    return TimeCategory.FULL_PERFORMANCE


def _expected(b: InsightBin, curve: ReferenceCurve, config: InsightConfig) -> float:
    if b.wind_speed_ms > config.cut_out_speed_ms:
        return 0.0
    return curve.expected_power(b.wind_speed_ms)


def _mean(values: Sequence[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return fmean(present) if present else None


def _max(values: Sequence[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return max(present) if present else None


def _daily(bins: Sequence[InsightBin], config: InsightConfig) -> list[DailyInsight]:
    hours = config.bin_size_s / 3600
    by_day: dict[date, list[InsightBin]] = {}
    for b in bins:
        by_day.setdefault(b.timestamp.astimezone(UTC).date(), []).append(b)
    result = []
    for day in sorted(by_day):
        group = by_day[day]
        result.append(
            DailyInsight(
                day=day,
                energy_kwh=sum(b.active_power_kw for b in group) * hours,
                underperformance_h=sum(_underperforming(b, config) for b in group) * hours,
                generator_mean_c=_mean([b.generator_temp_c for b in group]),
                generator_max_c=_max([b.generator_temp_c for b in group]),
                main_bearing_mean_c=_mean([b.main_bearing_temp_c for b in group]),
                main_bearing_max_c=_max([b.main_bearing_temp_c for b in group]),
                gearbox_oil_mean_c=_mean([b.gearbox_oil_temp_c for b in group]),
                gearbox_oil_max_c=_max([b.gearbox_oil_temp_c for b in group]),
                ambient_mean_c=_mean([b.ambient_temp_c for b in group]),
            )
        )
    return result


def _heatmap(bins: Sequence[InsightBin], config: InsightConfig) -> list[HeatCell]:
    cells: dict[tuple[date, int], list[InsightBin]] = {}
    for b in bins:
        t = b.timestamp.astimezone(UTC)
        cells.setdefault((t.date(), t.hour), []).append(b)
    result = []
    for (day, hour), group in sorted(cells.items()):
        assessable = [b for b in group if b.is_valid and b.deviation_pct is not None]
        share = (
            sum(_underperforming(b, config) for b in assessable) / len(assessable) * 100
            if assessable
            else None
        )
        result.append(HeatCell(day, hour, share, len(assessable)))
    return result


# Diagnosis rule (SPEC §5.3) -> component it points at
RULE_COMPONENT = {"R1": "yaw", "R2": "pitch", "R3": "generator", "R4": "blades"}
COMPONENT_NAMES = {
    "blades": "Rotorblätter",
    "pitch": "Pitchsystem",
    "yaw": "Gierantrieb",
    "main_bearing": "Hauptlager",
    "gearbox": "Getriebe",
    "generator": "Generator",
}


def _components(
    bins: Sequence[InsightBin], config: InsightConfig, open_event_rules: Sequence[str]
) -> list[Component]:
    flagged = {RULE_COMPONENT[r] for r in open_event_rules if r in RULE_COMPONENT}
    recent: Sequence[InsightBin] = []
    if bins:
        newest = max(b.timestamp for b in bins)
        cutoff = newest - timedelta(hours=config.component_window_h)
        recent = [b for b in bins if b.timestamp > cutoff]
    window = fmt_limit(config.component_window_h)

    temperatures: dict[str, tuple[Callable[[InsightBin], float | None], float]] = {
        "main_bearing": (lambda b: b.main_bearing_temp_c, config.warn_main_bearing_c),
        "gearbox": (lambda b: b.gearbox_oil_temp_c, config.warn_gearbox_oil_c),
        "generator": (lambda b: b.generator_temp_c, config.warn_generator_c),
    }
    result = []
    for key, name in COMPONENT_NAMES.items():
        if key in flagged:
            result.append(
                Component(
                    key, ComponentStatus.CRITICAL, f"{name}: Hauptursache des offenen Events."
                )
            )
            continue
        if key not in temperatures:
            reason = f"{name}: kein Befund in der Diagnose."
            result.append(Component(key, ComponentStatus.OK, reason))
            continue
        pick, limit = temperatures[key]
        peak = _max([pick(b) for b in recent])
        if peak is None:
            reason = f"{name}: keine Temperatur in den letzten {window} h gemessen."
            result.append(Component(key, ComponentStatus.UNKNOWN, reason))
        elif peak > limit:
            reason = (
                f"{name}: Maximum {fmt(peak)} °C in den letzten {window} h "
                f"über der Warngrenze {fmt_limit(limit)} °C."
            )
            result.append(Component(key, ComponentStatus.WARNING, reason))
        else:
            reason = f"{name}: Maximum {fmt(peak)} °C, Warngrenze {fmt_limit(limit)} °C."
            result.append(Component(key, ComponentStatus.OK, reason))
    return result


def turbine_insights(
    bins: Sequence[InsightBin],
    curve: ReferenceCurve,
    config: InsightConfig,
    open_event_rules: Sequence[str],
) -> Insights:
    """All cockpit figures for one turbine; `open_event_rules` = top diagnosis rule(s)."""
    hours = config.bin_size_s / 3600
    ordered = sorted(bins, key=lambda b: b.timestamp)

    category_hours: dict[TimeCategory, float] = {}
    losses: dict[LossCause, float] = {}
    for b in ordered:
        category = categorize(b, config)
        category_hours[category] = category_hours.get(category, 0.0) + hours
        cause = LOSS_CAUSES.get(category)
        if cause is not None:
            lost = max(0.0, _expected(b, curve, config) - b.active_power_kw) * hours
            if lost > 0:
                losses[cause] = losses.get(cause, 0.0) + lost

    total = len(ordered) * hours
    available = sum(h for c, h in category_hours.items() if c in AVAILABLE)
    return Insights(
        latest=ordered[-1] if ordered else None,
        energy_kwh=sum(b.active_power_kw for b in ordered) * hours,
        availability_pct=available / total * 100 if total else None,
        time_categories=[
            CategoryHours(c, category_hours[c]) for c in TimeCategory if c in category_hours
        ],
        losses=[Loss(c, kwh) for c, kwh in sorted(losses.items(), key=lambda x: -x[1])],
        daily=_daily(ordered, config),
        heatmap=_heatmap(ordered, config),
        components=_components(ordered, config, open_event_rules),
    )

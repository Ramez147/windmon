"""10-minute aggregation and event-time bin closing (SPEC §5.1). Pure.

Bin rules:
- fewer raw samples than the minimum already before filtering
  -> invalid, `insufficient_samples`
- enough usable samples after filtering -> valid, means over usable samples
- otherwise -> invalid, reason = most common filter reason (ties: FILTER_PRIORITY)
- invalid bins store means and sample_count over *all* raw samples of the bin,
  so filtered phases can still be plotted; valid bins over the usable ones
- a bin without any raw sample produces no row (nothing to average)
"""

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from statistics import fmean

from app.core.enums import FilterReason, StatusFlag
from app.preprocessing.filters import FILTER_PRIORITY, RawSample, TurbineLimits, filter_reason


@dataclass(frozen=True)
class BinConfig:
    bin_size_s: int
    expected_sample_interval_s: float
    min_samples_per_bin_pct: float

    @property
    def expected_samples(self) -> int:
        return round(self.bin_size_s / self.expected_sample_interval_s)

    @property
    def min_samples(self) -> int:
        # "at least 70 %": 60 expected -> 42; tolerance guards against float noise
        return math.ceil(self.expected_samples * self.min_samples_per_bin_pct / 100 - 1e-9)


@dataclass(frozen=True)
class AggregatedBin:
    timestamp: datetime
    wind_speed_ms: float
    active_power_kw: float
    pitch_angle_deg: float
    generator_temp_c: float
    yaw_error_deg: float
    status_flag: StatusFlag
    sample_count: int
    is_valid: bool
    filter_reason: FilterReason | None


def bin_start(ts: datetime, bin_size_s: int) -> datetime:
    """Start of the bin on the UTC wall-clock grid (:00, :10, :20 ... for 600 s)."""
    epoch = ts.timestamp()
    return datetime.fromtimestamp(math.floor(epoch / bin_size_s) * bin_size_s, UTC)


def group_by_bin(samples: Sequence[RawSample], bin_size_s: int) -> dict[datetime, list[RawSample]]:
    """Group samples by bin start, bins in ascending order."""
    groups: dict[datetime, list[RawSample]] = {}
    for sample in sorted(samples, key=lambda s: s.timestamp):
        groups.setdefault(bin_start(sample.timestamp, bin_size_s), []).append(sample)
    return groups


def _most_common_reason(reasons: Sequence[FilterReason]) -> FilterReason:
    counts = Counter(reasons)
    return max(FILTER_PRIORITY, key=lambda r: (counts[r], -FILTER_PRIORITY.index(r)))


def _most_common_status(samples: Sequence[RawSample]) -> StatusFlag:
    counts = Counter(s.status_flag for s in samples)
    # deterministic tie-break: enum declaration order
    return max(StatusFlag, key=lambda f: (counts[f], -list(StatusFlag).index(f)))


def _build(
    start: datetime,
    samples: Sequence[RawSample],
    *,
    is_valid: bool,
    reason: FilterReason | None,
) -> AggregatedBin:
    return AggregatedBin(
        timestamp=start,
        wind_speed_ms=fmean(s.wind_speed_ms for s in samples),
        active_power_kw=fmean(s.active_power_kw for s in samples),
        pitch_angle_deg=fmean(s.pitch_angle_deg for s in samples),
        generator_temp_c=fmean(s.generator_temp_c for s in samples),
        yaw_error_deg=fmean(s.yaw_error_deg for s in samples),
        status_flag=_most_common_status(samples),
        sample_count=len(samples),
        is_valid=is_valid,
        filter_reason=reason,
    )


def aggregate_bin(
    start: datetime,
    samples: Sequence[RawSample],
    limits: TurbineLimits,
    config: BinConfig,
) -> AggregatedBin | None:
    if not samples:
        return None
    if len(samples) < config.min_samples:
        return _build(start, samples, is_valid=False, reason=FilterReason.INSUFFICIENT_SAMPLES)

    usable: list[RawSample] = []
    reasons: list[FilterReason] = []
    for sample in samples:
        reason = filter_reason(sample, limits)
        if reason is None:
            usable.append(sample)
        else:
            reasons.append(reason)

    if len(usable) >= config.min_samples:
        return _build(start, usable, is_valid=True, reason=None)
    return _build(start, samples, is_valid=False, reason=_most_common_reason(reasons))


def pending_range(
    last_bin: datetime | None,
    first_raw: datetime | None,
    watermark: datetime | None,
    bin_size_s: int,
    grace_s: float,
    max_bins: int,
) -> tuple[datetime, datetime, bool] | None:
    """Closed, not yet aggregated bins of one turbine as [from, to) plus "more pending".

    A bin is closed once the turbine's latest raw timestamp (watermark) is at least
    bin end + grace. Aggregation continues after the last stored bin; samples that
    arrive later for already stored bins are not re-aggregated (C2).
    """
    if first_raw is None or watermark is None:
        return None
    size = timedelta(seconds=bin_size_s)
    start = last_bin + size if last_bin is not None else bin_start(first_raw, bin_size_s)
    closed_until = bin_start(watermark - timedelta(seconds=grace_s) - size, bin_size_s) + size
    if start >= closed_until:
        return None
    end = min(closed_until, start + max_bins * size)
    return start, end, end < closed_until

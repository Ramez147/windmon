"""Protective filters and 10-minute aggregation (SPEC §5.1), pure functions."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.enums import FilterReason, StatusFlag
from app.preprocessing.aggregation import (
    BinConfig,
    aggregate_bin,
    bin_start,
    group_by_bin,
    pending_range,
)
from app.preprocessing.filters import RawSample, TurbineLimits, filter_reason

LIMITS = TurbineLimits(cut_in_speed_ms=3.0, cut_out_speed_ms=25.0)
CONFIG = BinConfig(bin_size_s=600, expected_sample_interval_s=10, min_samples_per_bin_pct=70)
BIN = datetime(2026, 11, 2, 12, 10, tzinfo=UTC)


def raw(
    second: int = 0,
    wind: float = 8.0,
    power: float = 900.0,
    status: StatusFlag = StatusFlag.OPERATING,
    pitch: float = 0.0,
    temp: float = 60.0,
    yaw: float = 0.0,
) -> RawSample:
    return RawSample(
        timestamp=BIN + timedelta(seconds=second),
        wind_speed_ms=wind,
        active_power_kw=power,
        pitch_angle_deg=pitch,
        generator_temp_c=temp,
        yaw_error_deg=yaw,
        status_flag=status,
    )


def full_bin(n: int = 60, **kwargs: object) -> list[RawSample]:
    return [raw(second=10 * i, **kwargs) for i in range(n)]  # type: ignore[arg-type]


# --- filters ---------------------------------------------------------------


def test_storm_with_zero_power_is_filtered() -> None:
    assert filter_reason(raw(wind=27.0, power=0.0), LIMITS) is FilterReason.STORM


def test_wind_exactly_at_cut_out_is_not_storm() -> None:
    assert filter_reason(raw(wind=25.0), LIMITS) is None


def test_low_wind_is_filtered() -> None:
    assert filter_reason(raw(wind=2.9, power=0.0), LIMITS) is FilterReason.LOW_WIND


def test_wind_exactly_at_cut_in_is_kept() -> None:
    assert filter_reason(raw(wind=3.0), LIMITS) is None


@pytest.mark.parametrize(
    "status", [StatusFlag.STOPPED, StatusFlag.MAINTENANCE, StatusFlag.CURTAILED]
)
def test_non_operating_status_is_filtered(status: StatusFlag) -> None:
    assert filter_reason(raw(status=status), LIMITS) is FilterReason.STATUS


def test_fault_is_filtered_as_fault() -> None:
    assert filter_reason(raw(status=StatusFlag.FAULT), LIMITS) is FilterReason.FAULT


def test_wind_filters_apply_regardless_of_status() -> None:
    assert filter_reason(raw(wind=27.0, status=StatusFlag.STOPPED), LIMITS) is FilterReason.STORM
    assert filter_reason(raw(wind=1.0, status=StatusFlag.FAULT), LIMITS) is FilterReason.LOW_WIND


def test_normal_operation_passes() -> None:
    assert filter_reason(raw(), LIMITS) is None


# --- bin grid --------------------------------------------------------------


@pytest.mark.parametrize(
    ("ts", "expected"),
    [
        (datetime(2026, 11, 2, 12, 0, 0, tzinfo=UTC), datetime(2026, 11, 2, 12, 0, tzinfo=UTC)),
        (
            datetime(2026, 11, 2, 12, 9, 59, 999999, tzinfo=UTC),
            datetime(2026, 11, 2, 12, 0, tzinfo=UTC),
        ),
        (datetime(2026, 11, 2, 12, 10, 0, tzinfo=UTC), datetime(2026, 11, 2, 12, 10, tzinfo=UTC)),
        (
            datetime(2026, 11, 2, 12, 20, 0, 1, tzinfo=UTC),
            datetime(2026, 11, 2, 12, 20, tzinfo=UTC),
        ),
        (datetime(2026, 11, 2, 23, 59, 59, tzinfo=UTC), datetime(2026, 11, 2, 23, 50, tzinfo=UTC)),
    ],
)
def test_bin_start_uses_wall_clock_grid(ts: datetime, expected: datetime) -> None:
    assert bin_start(ts, 600) == expected


def test_bin_start_normalizes_other_offsets_to_utc() -> None:
    from datetime import timezone

    ts = datetime(2026, 11, 2, 13, 15, tzinfo=timezone(timedelta(hours=1)))

    assert bin_start(ts, 600) == datetime(2026, 11, 2, 12, 10, tzinfo=UTC)


def test_group_by_bin_splits_on_grid_boundaries() -> None:
    samples = [raw(second=s) for s in (-1, 0, 599, 600)]

    groups = group_by_bin(samples, 600)

    assert list(groups) == [BIN - timedelta(minutes=10), BIN, BIN + timedelta(minutes=10)]
    assert [len(g) for g in groups.values()] == [1, 2, 1]


# --- aggregation -----------------------------------------------------------


def test_min_samples_is_seventy_percent_of_expected() -> None:
    assert CONFIG.expected_samples == 60
    assert CONFIG.min_samples == 42


def test_valid_bin_has_correct_means() -> None:
    samples = [
        raw(
            second=10 * i,
            wind=8.0 + (i % 2),
            power=900.0 + 10 * i,
            pitch=1.0,
            temp=50 + i,
            yaw=-2.0,
        )
        for i in range(60)
    ]

    result = aggregate_bin(BIN, samples, LIMITS, CONFIG)

    assert result is not None
    assert result.timestamp == BIN
    assert result.is_valid
    assert result.filter_reason is None
    assert result.sample_count == 60
    assert result.wind_speed_ms == pytest.approx(8.5)
    assert result.active_power_kw == pytest.approx(900.0 + 10 * 29.5)
    assert result.pitch_angle_deg == pytest.approx(1.0)
    assert result.generator_temp_c == pytest.approx(50 + 29.5)
    assert result.yaw_error_deg == pytest.approx(-2.0)
    assert result.status_flag is StatusFlag.OPERATING


def test_valid_bin_means_exclude_filtered_samples() -> None:
    samples = full_bin(50, wind=10.0, power=1600.0) + [
        raw(second=500 + i, wind=2.0, power=0.0) for i in range(10)
    ]

    result = aggregate_bin(BIN, samples, LIMITS, CONFIG)

    assert result is not None and result.is_valid
    assert result.sample_count == 50
    assert result.wind_speed_ms == pytest.approx(10.0)
    assert result.active_power_kw == pytest.approx(1600.0)


def test_bin_with_exactly_seventy_percent_valid_samples_is_valid() -> None:
    samples = full_bin(42) + [
        raw(second=420 + 10 * i, status=StatusFlag.CURTAILED) for i in range(18)
    ]

    result = aggregate_bin(BIN, samples, LIMITS, CONFIG)

    assert result is not None
    assert result.is_valid
    assert result.sample_count == 42


def test_bin_just_below_seventy_percent_is_invalid() -> None:
    samples = full_bin(41) + [
        raw(second=410 + 10 * i, status=StatusFlag.CURTAILED) for i in range(19)
    ]

    result = aggregate_bin(BIN, samples, LIMITS, CONFIG)

    assert result is not None
    assert not result.is_valid
    assert result.filter_reason is FilterReason.STATUS


def test_storm_bin_is_invalid_with_reason_storm() -> None:
    result = aggregate_bin(
        BIN, full_bin(wind=27.0, power=0.0, status=StatusFlag.STOPPED), LIMITS, CONFIG
    )

    assert result is not None
    assert not result.is_valid
    assert result.filter_reason is FilterReason.STORM
    assert result.active_power_kw == 0.0
    assert result.wind_speed_ms == pytest.approx(27.0)


def test_low_wind_bin_is_invalid_with_reason_low_wind() -> None:
    result = aggregate_bin(BIN, full_bin(wind=2.0, power=0.0), LIMITS, CONFIG)

    assert result is not None
    assert result.filter_reason is FilterReason.LOW_WIND


def test_mixed_reasons_use_the_most_common() -> None:
    samples = (
        [raw(second=i, wind=27.0, power=0.0) for i in range(15)]
        + [raw(second=100 + i, status=StatusFlag.FAULT) for i in range(25)]
        + [raw(second=200 + i, wind=2.0) for i in range(5)]
        + [raw(second=300 + i) for i in range(15)]
    )

    result = aggregate_bin(BIN, samples, LIMITS, CONFIG)

    assert result is not None
    assert not result.is_valid
    assert result.filter_reason is FilterReason.FAULT


def test_tie_between_reasons_is_broken_by_fixed_priority() -> None:
    samples = [raw(second=i, status=StatusFlag.MAINTENANCE) for i in range(30)] + [
        raw(second=100 + i, wind=26.0) for i in range(30)
    ]

    result = aggregate_bin(BIN, samples, LIMITS, CONFIG)

    assert result is not None
    assert result.filter_reason is FilterReason.STORM


def test_bin_too_thin_before_filtering_is_insufficient_samples() -> None:
    # 30 storm samples: also filtered, but the bin was already too thin
    result = aggregate_bin(BIN, full_bin(30, wind=27.0, power=0.0), LIMITS, CONFIG)

    assert result is not None
    assert not result.is_valid
    assert result.filter_reason is FilterReason.INSUFFICIENT_SAMPLES
    assert result.sample_count == 30


def test_invalid_bin_means_and_count_cover_all_samples() -> None:
    samples = full_bin(20, wind=10.0, power=1600.0) + [
        raw(second=200 + 10 * i, wind=26.0, power=0.0) for i in range(40)
    ]

    result = aggregate_bin(BIN, samples, LIMITS, CONFIG)

    assert result is not None
    assert result.filter_reason is FilterReason.STORM
    assert result.sample_count == 60
    assert result.wind_speed_ms == pytest.approx((20 * 10.0 + 40 * 26.0) / 60)


def test_status_flag_is_most_common_value() -> None:
    samples = [raw(second=i, status=StatusFlag.STOPPED) for i in range(40)] + [
        raw(second=100 + i) for i in range(20)
    ]

    result = aggregate_bin(BIN, samples, LIMITS, CONFIG)

    assert result is not None
    assert result.status_flag is StatusFlag.STOPPED


def test_empty_bin_produces_no_row() -> None:
    assert aggregate_bin(BIN, [], LIMITS, CONFIG) is None


def test_other_sample_interval_changes_expected_samples() -> None:
    config = BinConfig(bin_size_s=600, expected_sample_interval_s=5, min_samples_per_bin_pct=70)

    assert config.expected_samples == 120
    assert config.min_samples == 84


# --- event-time watermark --------------------------------------------------

T = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
GRACE = 30


def test_nothing_pending_without_raw_data() -> None:
    assert pending_range(None, None, None, 600, GRACE, 100) is None


def test_bin_closes_once_watermark_reaches_end_plus_grace() -> None:
    first = T
    watermark = T + timedelta(minutes=10, seconds=GRACE)

    assert pending_range(None, first, watermark, 600, GRACE, 100) == (
        T,
        T + timedelta(minutes=10),
        False,
    )


def test_bin_stays_open_one_second_before_grace_ends() -> None:
    watermark = T + timedelta(minutes=10, seconds=GRACE - 1)

    assert pending_range(None, T, watermark, 600, GRACE, 100) is None


def test_continues_after_last_aggregated_bin() -> None:
    watermark = T + timedelta(minutes=40)

    result = pending_range(T, T, watermark, 600, GRACE, 100)

    # 12:10 and 12:20 are closed; 12:30 needs a watermark of 12:40:30
    assert result == (T + timedelta(minutes=10), T + timedelta(minutes=30), False)


def test_batch_limit_reports_more_pending() -> None:
    watermark = T + timedelta(hours=10)

    result = pending_range(None, T, watermark, 600, GRACE, 6)

    assert result == (T, T + timedelta(hours=1), True)


def test_first_raw_sample_mid_bin_starts_at_its_bin() -> None:
    first = T + timedelta(minutes=4, seconds=20)
    watermark = T + timedelta(minutes=11)

    assert pending_range(None, first, watermark, 600, GRACE, 100) == (
        T,
        T + timedelta(minutes=10),
        False,
    )


def test_nothing_pending_when_everything_is_aggregated() -> None:
    watermark = T + timedelta(minutes=19)

    assert pending_range(T, T, watermark, 600, GRACE, 100) is None

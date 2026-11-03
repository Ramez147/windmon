import asyncio
import itertools
import json
from datetime import UTC, datetime, timedelta

import pytest

from windsim.clock import Simulation, backfill_start
from windsim.config import SimSettings
from windsim.malformed import MalformedInjector
from windsim.model import ParkModel
from windsim.seed import TurbineSpec

NOW = datetime(2026, 11, 3, 12, 0, 3, tzinfo=UTC)


class FakeTime:
    """Wall clock stands still during the backfill; sleeping advances it."""

    def __init__(self) -> None:
        self.wall = NOW
        self.mono = 0.0
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self.wall

    def monotonic(self) -> float:
        return self.mono

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.wall += timedelta(seconds=seconds)
        self.mono += seconds


class Recorder:
    def __init__(self) -> None:
        self.batches: list[list[bytes]] = []

    async def publish(self, bodies: list[bytes]) -> None:
        self.batches.append(list(bodies))

    def messages(self) -> list[dict[str, object]]:
        return [json.loads(b) for batch in self.batches for b in batch]


def make_simulation(
    settings: SimSettings,
    turbines: list[TurbineSpec],
    fake: FakeTime,
    recorder: Recorder,
    *,
    malformed_rate: float = 0.0,
    time_factor: float = 0.0,
    align_s: float | None = None,
) -> Simulation:
    return Simulation(
        model=ParkModel(settings, turbines),
        injector=MalformedInjector(malformed_rate, seed=1),
        publish=recorder.publish,
        backfill_days=1 / 24,  # one hour = 360 steps
        interval_s=10,
        time_factor=time_factor,
        batch_size=100,
        align_s=align_s,
        now=fake.now,
        sleep=fake.sleep,
        monotonic=fake.monotonic,
    )


def test_backfill_start_is_aligned_to_sample_grid() -> None:
    start = backfill_start(NOW, days=8, align_s=10)

    assert start == datetime(2026, 10, 26, 12, 0, 0, tzinfo=UTC)
    assert start.tzinfo == UTC


def test_backfill_start_is_aligned_to_bin_grid() -> None:
    now = datetime(2026, 11, 3, 12, 7, 33, tzinfo=UTC)

    assert backfill_start(now, days=8, align_s=600) == datetime(2026, 10, 26, 12, 0, tzinfo=UTC)


def test_alignment_must_be_multiple_of_interval(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    with pytest.raises(ValueError, match="multiple"):
        Simulation(
            model=ParkModel(settings, turbines),
            injector=MalformedInjector(0.0, seed=1),
            publish=Recorder().publish,
            backfill_days=1,
            interval_s=10,
            time_factor=0,
            batch_size=10,
            align_s=605,
        )


def test_aligned_simulation_starts_on_bin_boundary(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    fake, recorder = FakeTime(), Recorder()
    fake.wall = datetime(2026, 11, 3, 12, 7, 33, tzinfo=UTC)
    simulation = make_simulation(settings, turbines, fake, recorder, align_s=600)

    asyncio.run(simulation.run(max_steps=1))

    assert simulation.start == datetime(2026, 11, 3, 11, 0, tzinfo=UTC)


def test_backfill_runs_without_sleeping_in_batches_then_switches_to_live(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    fake, recorder = FakeTime(), Recorder()
    simulation = make_simulation(settings, turbines, fake, recorder)

    asyncio.run(simulation.run(max_steps=365))

    # 12:00:00 - 1h = 11:00:00 ... 12:00:00 lie in the past/now -> 361 backfill steps
    backfill_messages = 361 * 4
    assert sum(len(b) for b in recorder.batches[:15]) == backfill_messages
    assert all(len(b) == 100 for b in recorder.batches[:14])
    # live: one batch per step, each after a sleep until its timestamp
    assert [len(b) for b in recorder.batches[15:]] == [4, 4, 4, 4]
    assert simulation.live
    assert fake.sleeps == [7.0, 10.0, 10.0, 10.0]
    assert simulation.published_valid == 365 * 4


def test_timestamps_are_continuous_across_backfill_and_live(
    settings: SimSettings, turbines: list[TurbineSpec]
) -> None:
    fake, recorder = FakeTime(), Recorder()

    asyncio.run(make_simulation(settings, turbines, fake, recorder).run(max_steps=365))

    stamps = sorted({datetime.fromisoformat(str(m["timestamp"])) for m in recorder.messages()})
    assert len(stamps) == 365
    assert all(b - a == timedelta(seconds=10) for a, b in itertools.pairwise(stamps))
    assert stamps[0] == datetime(2026, 11, 3, 11, 0, 0, tzinfo=UTC)


def test_malformed_messages_are_extra(settings: SimSettings, turbines: list[TurbineSpec]) -> None:
    fake, recorder = FakeTime(), Recorder()
    simulation = make_simulation(settings, turbines, fake, recorder, malformed_rate=0.5)

    asyncio.run(simulation.run(max_steps=100))

    assert simulation.published_valid == 400
    assert simulation.published_malformed > 100
    assert len(recorder.messages()) == 400 + simulation.published_malformed


def test_time_factor_throttles_backfill(settings: SimSettings, turbines: list[TurbineSpec]) -> None:
    fake, recorder = FakeTime(), Recorder()
    # 3600 simulated seconds at factor 360 -> about 10 real seconds
    simulation = make_simulation(settings, turbines, fake, recorder, time_factor=360)

    asyncio.run(simulation.run(max_steps=361))

    assert sum(fake.sleeps) == pytest.approx(10.0)

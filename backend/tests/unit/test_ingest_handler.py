"""BatchHandler orchestration with fakes: ack/nack, DLQ and backoff behaviour (C4)."""

import asyncio
from collections.abc import Sequence
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.backoff import Backoff
from app.ingestion.consumer import BatchHandler, is_transient_db_error
from app.ingestion.registry import TurbineRegistry
from tests.unit.test_ingest_batch import CONTEXT, NOW, T1, body


class FakeDelivery:
    def __init__(self, payload: bytes) -> None:
        self._body = payload
        self.acked: bool | None = None
        self.nacked: tuple[bool, bool] | None = None

    @property
    def body(self) -> bytes:
        return self._body

    async def ack(self, multiple: bool = False) -> None:
        self.acked = multiple

    async def nack(self, multiple: bool = False, requeue: bool = True) -> None:
        self.nacked = (multiple, requeue)


class FakeDb:
    """Fails the next `fail_times` inserts with `error`, otherwise stores rows."""

    def __init__(self, error: Exception | None = None, fail_times: int = 0) -> None:
        self.rows: list[dict[str, Any]] = []
        self.error = error
        self.fail_times = fail_times

    def insert(self, rows: Sequence[dict[str, Any]]) -> int:
        if self.fail_times:
            self.fail_times -= 1
            assert self.error is not None
            raise self.error
        new = [r for r in rows if r not in self.rows]
        self.rows.extend(new)
        return len(new)


def operational_error() -> OperationalError:
    return OperationalError("INSERT", {}, Exception("connection refused"))


def integrity_error() -> IntegrityError:
    return IntegrityError("INSERT", {}, Exception("fk violation"))


class Harness:
    def __init__(self, db: FakeDb) -> None:
        self.db = db
        self.dlq: list[tuple[bytes, str]] = []
        self.sleeps: list[float] = []
        registry = TurbineRegistry(lambda: CONTEXT.turbines, CONTEXT.limits)
        registry.refresh()
        self.handler = BatchHandler(
            registry=registry,
            insert_rows=db.insert,
            dead_letter=self._dead_letter,
            backoff=Backoff(1.0, 4.0),
            sleep=self._sleep,
            clock=lambda: NOW,
        )

    async def _dead_letter(self, payload: bytes, reason: str) -> None:
        self.dlq.append((payload, reason))

    async def _sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)

    def handle(self, batch: Sequence[FakeDelivery]) -> None:
        asyncio.run(self.handler.handle(batch))


def test_valid_and_invalid_messages_are_stored_dead_lettered_and_acked() -> None:
    harness = Harness(FakeDb())
    bad = body(wind_speed_ms=-1)
    batch = [FakeDelivery(body()), FakeDelivery(bad)]

    harness.handle(batch)

    assert len(harness.db.rows) == 1
    assert harness.dlq == [(bad, harness.dlq[0][1])]
    assert "wind_speed_ms" in harness.dlq[0][1]
    assert batch[-1].acked is True
    assert harness.handler.inserted == 1
    assert harness.handler.rejected == 1


def test_duplicate_is_acked_and_not_dead_lettered() -> None:
    harness = Harness(FakeDb())

    harness.handle([FakeDelivery(body())])
    harness.handle([FakeDelivery(body())])

    assert len(harness.db.rows) == 1
    assert harness.dlq == []
    assert harness.handler.duplicates == 1


def test_db_outage_requeues_batch_without_dead_lettering() -> None:
    harness = Harness(FakeDb(error=operational_error(), fail_times=1))
    batch = [FakeDelivery(body()), FakeDelivery(body(wind_speed_ms=-1))]

    harness.handle(batch)

    assert batch[-1].nacked == (True, True)
    assert batch[-1].acked is None
    assert harness.dlq == []  # also the invalid one: it is handled on redelivery
    assert harness.sleeps == [1.0]


def test_backoff_grows_during_outage_and_resets_after_success() -> None:
    harness = Harness(FakeDb(error=operational_error(), fail_times=3))

    for _ in range(4):
        harness.handle([FakeDelivery(body())])
    harness.db.error, harness.db.fail_times = operational_error(), 1
    harness.handle([FakeDelivery(body(timestamp="2026-11-03T11:00:10+00:00"))])

    assert harness.sleeps == [1.0, 2.0, 4.0, 1.0]
    assert len(harness.db.rows) == 1


def test_non_transient_db_error_falls_back_to_rows_and_dead_letters_only_the_bad_row() -> None:
    db = FakeDb(error=integrity_error(), fail_times=2)  # batch insert + first row fail
    harness = Harness(db)
    first, second = body(), body(timestamp="2026-11-03T11:00:10+00:00")
    batch = [FakeDelivery(first), FakeDelivery(second)]

    harness.handle(batch)

    assert [payload for payload, _ in harness.dlq] == [first]
    assert "database rejected row" in harness.dlq[0][1]
    assert len(db.rows) == 1
    assert batch[-1].acked is True


def test_empty_batch_is_ignored() -> None:
    harness = Harness(FakeDb())

    harness.handle([])

    assert harness.db.rows == []


@pytest.mark.parametrize(
    ("error", "transient"),
    [(operational_error(), True), (integrity_error(), False)],
)
def test_transient_classification(error: Exception, transient: bool) -> None:
    assert is_transient_db_error(error) is transient


def test_registry_keeps_last_state_when_refresh_fails() -> None:
    calls = {"n": 0}

    def loader() -> Any:
        calls["n"] += 1
        if calls["n"] > 1:
            raise operational_error()
        return CONTEXT.turbines

    registry = TurbineRegistry(loader, CONTEXT.limits)
    registry.refresh()
    registry.try_refresh()

    assert T1 in registry.context(NOW).turbines

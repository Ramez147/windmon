import time
from contextlib import AbstractContextManager
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from app.core.db import wait_for_database


class _Connection(AbstractContextManager["_Connection"]):
    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, statement: Any) -> None:
        return None


class FlakyEngine:
    """Fails `failures` times with OperationalError, then connects."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.attempts = 0

    def connect(self) -> _Connection:
        self.attempts += 1
        if self.attempts <= self.failures:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))
        return _Connection()


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    recorded: list[float] = []
    monkeypatch.setattr(time, "sleep", recorded.append)
    return recorded


def wait(engine: FlakyEngine, max_attempts: int) -> None:
    fake: Any = engine
    engine_arg: Engine = fake
    wait_for_database(engine_arg, max_attempts=max_attempts, initial_backoff_s=1, max_backoff_s=3)


def test_returns_after_transient_failures_with_capped_exponential_backoff(
    sleeps: list[float],
) -> None:
    engine = FlakyEngine(failures=3)

    wait(engine, max_attempts=5)

    assert engine.attempts == 4
    assert sleeps == [1, 2, 3]


def test_raises_after_max_attempts(sleeps: list[float]) -> None:
    engine = FlakyEngine(failures=10)

    with pytest.raises(OperationalError):
        wait(engine, max_attempts=3)

    assert engine.attempts == 3
    assert sleeps == [1, 2]

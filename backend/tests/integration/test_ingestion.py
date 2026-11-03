"""Ingestion end to end against real RabbitMQ and PostgreSQL (SPEC §4).

Every test declares its own uniquely named exchanges/queues and removes them
afterwards, so tests never see each other's (or the running stack's) messages.
"""

import asyncio
import contextlib
import json
import uuid
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aio_pika
import pytest
from aio_pika.abc import AbstractIncomingMessage
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select

from app.api.main import create_app
from app.core.config import Settings
from app.ingestion import consumer
from app.ingestion.amqp import ERROR_REASON_HEADER, ERROR_SOURCE_HEADER, persistent_json
from app.ingestion.topology import declare_topology
from app.models import RawTelemetry
from app.seed.loader import SeedResult

pytestmark = pytest.mark.integration

T1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
TIMEOUT_S = 15.0


@pytest.fixture
def amqp_settings(
    db_settings: Settings, first_seed: SeedResult, tmp_path: Path
) -> Iterator[Settings]:
    prefix = f"test-{uuid.uuid4().hex[:8]}"
    test_settings = db_settings.model_copy(
        update={
            "amqp_exchange": f"{prefix}.telemetry",
            "amqp_queue": f"{prefix}.telemetry.raw",
            "amqp_dlx": f"{prefix}.telemetry.dlx",
            "amqp_dlq": f"{prefix}.telemetry.dlq",
            "amqp_routing_key": f"{prefix}.raw",
            "ingest_batch_max_wait_s": 0.1,
            "heartbeat_file": tmp_path / "heartbeat",
        }
    )
    yield test_settings
    asyncio.run(_delete_topology(test_settings))


async def _delete_topology(settings: Settings) -> None:
    connection = await aio_pika.connect(settings.amqp_url)
    async with connection:
        channel = await connection.channel()
        for queue in (settings.amqp_queue, settings.amqp_dlq):
            await channel.queue_delete(queue)
        for exchange in (settings.amqp_exchange, settings.amqp_dlx):
            await channel.exchange_delete(exchange)


def sample(**overrides: Any) -> bytes:
    data: dict[str, Any] = {
        "turbine_id": str(T1),
        # microseconds make every test's timestamp unique in the shared test DB
        "timestamp": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
        "wind_speed_ms": 8.0,
        "active_power_kw": 900.0,
        "pitch_angle_deg": 0.0,
        "generator_temp_c": 60.0,
        "yaw_error_deg": 1.5,
        "status_flag": "OPERATING",
    }
    data.update(overrides)
    return json.dumps(data).encode()


def timestamp_of(body: bytes) -> datetime:
    return datetime.fromisoformat(json.loads(body)["timestamp"])


async def publish(settings: Settings, *bodies: bytes) -> None:
    connection = await aio_pika.connect(settings.amqp_url)
    async with connection:
        channel = await connection.channel(publisher_confirms=True)
        topology = await declare_topology(channel, settings)
        for body in bodies:
            await topology.exchange.publish(
                persistent_json(body), routing_key=settings.amqp_routing_key
            )


async def drain(settings: Settings, queue_name: str) -> list[AbstractIncomingMessage]:
    connection = await aio_pika.connect(settings.amqp_url)
    async with connection:
        channel = await connection.channel()
        await declare_topology(channel, settings)
        queue = await channel.get_queue(queue_name)
        messages = []
        while (message := await queue.get(no_ack=True, fail=False)) is not None:
            messages.append(message)
        return messages


async def ready_count(settings: Settings, queue_name: str) -> int:
    connection = await aio_pika.connect(settings.amqp_url)
    async with connection:
        channel = await connection.channel()
        queue = await channel.declare_queue(queue_name, passive=True)
        count = queue.declaration_result.message_count
        return int(count or 0)


async def run_consumer_until(settings: Settings, condition: Callable[[], Awaitable[bool]]) -> None:
    task = asyncio.create_task(consumer.run(settings))
    try:
        deadline = asyncio.get_running_loop().time() + TIMEOUT_S
        while not await condition():
            if task.done():
                task.result()  # surface consumer crashes
            if asyncio.get_running_loop().time() > deadline:
                raise AssertionError("condition not reached in time")
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.3)  # let the ack go out
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def rows_at(engine: Engine, ts: datetime) -> int:
    with engine.connect() as connection:
        query = select(func.count()).where(
            RawTelemetry.turbine_id == T1, RawTelemetry.timestamp == ts
        )
        return int(connection.execute(query).scalar_one())


# --- consumer --------------------------------------------------------------


def test_valid_message_is_stored_and_acked(amqp_settings: Settings, engine: Engine) -> None:
    body = sample()

    async def scenario() -> None:
        await publish(amqp_settings, body)

        async def stored() -> bool:
            return rows_at(engine, timestamp_of(body)) == 1

        await run_consumer_until(amqp_settings, stored)

    asyncio.run(scenario())

    assert asyncio.run(ready_count(amqp_settings, amqp_settings.amqp_queue)) == 0
    assert asyncio.run(ready_count(amqp_settings, amqp_settings.amqp_dlq)) == 0


def test_invalid_message_goes_to_dlq_with_reason(amqp_settings: Settings, engine: Engine) -> None:
    body = sample(wind_speed_ms=-3.0)

    async def scenario() -> None:
        await publish(amqp_settings, body)

        async def dead_lettered() -> bool:
            return await ready_count(amqp_settings, amqp_settings.amqp_dlq) == 1

        await run_consumer_until(amqp_settings, dead_lettered)

    asyncio.run(scenario())

    [message] = asyncio.run(drain(amqp_settings, amqp_settings.amqp_dlq))
    assert message.body == body
    assert "wind_speed_ms" in str(message.headers[ERROR_REASON_HEADER])
    assert message.headers[ERROR_SOURCE_HEADER] == "ingestion"
    assert message.delivery_mode == aio_pika.DeliveryMode.PERSISTENT
    assert rows_at(engine, timestamp_of(body)) == 0
    assert asyncio.run(ready_count(amqp_settings, amqp_settings.amqp_queue)) == 0


def test_non_json_message_goes_to_dlq(amqp_settings: Settings) -> None:
    async def scenario() -> None:
        await publish(amqp_settings, b"this is not json")

        async def dead_lettered() -> bool:
            return await ready_count(amqp_settings, amqp_settings.amqp_dlq) == 1

        await run_consumer_until(amqp_settings, dead_lettered)

    asyncio.run(scenario())

    [message] = asyncio.run(drain(amqp_settings, amqp_settings.amqp_dlq))
    assert message.body == b"this is not json"
    assert message.headers[ERROR_REASON_HEADER]


def test_duplicate_message_is_stored_once_and_not_dead_lettered(
    amqp_settings: Settings, engine: Engine
) -> None:
    body = sample()
    # Markers are published last; once a marker is stored, the duplicates before it
    # were processed as well
    first_marker, second_marker = sample(), sample()

    async def stored(marker: bytes) -> bool:
        return rows_at(engine, timestamp_of(marker)) == 1

    async def scenario() -> None:
        # same batch: collapsed by classify_batch
        await publish(amqp_settings, body, body, first_marker)
        await run_consumer_until(amqp_settings, lambda: stored(first_marker))
        # separate batch: hits ON CONFLICT DO NOTHING in the database
        await publish(amqp_settings, body, second_marker)
        await run_consumer_until(amqp_settings, lambda: stored(second_marker))

    asyncio.run(scenario())

    assert rows_at(engine, timestamp_of(body)) == 1
    assert asyncio.run(ready_count(amqp_settings, amqp_settings.amqp_queue)) == 0
    assert asyncio.run(ready_count(amqp_settings, amqp_settings.amqp_dlq)) == 0


# --- API ---------------------------------------------------------------------


def test_post_valid_returns_202_and_publishes_to_queue(amqp_settings: Settings) -> None:
    body = sample()

    with TestClient(create_app(amqp_settings)) as client:
        response = client.post(
            "/api/v1/ingest/telemetry", content=body, headers={"content-type": "application/json"}
        )

    assert response.status_code == 202
    assert response.json() == {"status": "accepted"}
    [message] = asyncio.run(drain(amqp_settings, amqp_settings.amqp_queue))
    assert message.body == body
    assert asyncio.run(ready_count(amqp_settings, amqp_settings.amqp_dlq)) == 0


def test_post_invalid_returns_422_and_dead_letters(amqp_settings: Settings) -> None:
    body = sample(status_flag="RUNNING", rotor_rpm=12)

    with TestClient(create_app(amqp_settings)) as client:
        response = client.post(
            "/api/v1/ingest/telemetry", content=body, headers={"content-type": "application/json"}
        )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any("status_flag" in error for error in detail)
    assert any("rotor_rpm" in error for error in detail)
    [message] = asyncio.run(drain(amqp_settings, amqp_settings.amqp_dlq))
    assert message.body == body
    assert message.headers[ERROR_SOURCE_HEADER] == "api"
    assert "status_flag" in str(message.headers[ERROR_REASON_HEADER])
    assert asyncio.run(ready_count(amqp_settings, amqp_settings.amqp_queue)) == 0


def test_health_and_openapi_docs(amqp_settings: Settings) -> None:
    with TestClient(create_app(amqp_settings)) as client:
        assert client.get("/api/v1/health").json() == {"status": "ok"}
        assert client.get("/api/docs").status_code == 200
        paths = client.get("/api/openapi.json").json()["paths"]

    assert "/api/v1/ingest/telemetry" in paths

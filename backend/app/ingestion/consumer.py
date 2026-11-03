"""Ingestion consumer: telemetry.raw -> validate -> raw_telemetry (SPEC §4, C4).

Per batch:
1. classify (pure): valid rows / rejects with reason
2. insert valid rows in one transaction (ON CONFLICT DO NOTHING)
3. dead-letter rejects ourselves with `x-error-reason`
4. ack the whole batch (multiple=True)

Transient DB errors: nack(requeue=True) for the batch, back off, nothing goes to
the DLQ. The insert happens before dead-lettering so a requeued batch never
produces duplicate DLQ entries. Non-transient DB errors fall back to row-by-row
inserts so a single bad row cannot block the queue.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any, Protocol

import aio_pika
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError

from app.core.backoff import Backoff
from app.core.config import Settings, get_settings
from app.core.db import make_engine, wait_for_database
from app.core.heartbeat import heartbeat_loop
from app.core.logging import configure_logging
from app.ingestion.amqp import connect_with_retry, publish_to_dlq
from app.ingestion.batch import ClassifiedBatch, classify_batch
from app.ingestion.registry import TurbineRegistry
from app.ingestion.topology import declare_topology
from app.repositories.raw_telemetry import insert_raw_telemetry
from app.repositories.telemetry import count_samples_in_aggregated_bins
from app.repositories.turbines import load_turbine_infos
from app.schemas.telemetry import ValidationLimits

logger = logging.getLogger(__name__)

SOURCE = "ingestion"
STATS_INTERVAL_S = 10.0


class Delivery(Protocol):
    @property
    def body(self) -> bytes: ...

    async def ack(self, multiple: bool = False) -> None: ...

    async def nack(self, multiple: bool = False, requeue: bool = True) -> None: ...


InsertRows = Callable[[Sequence[dict[str, Any]]], int]
DeadLetter = Callable[[bytes, str], Awaitable[None]]


def is_transient_db_error(exc: BaseException) -> bool:
    if isinstance(exc, OperationalError | InterfaceError):
        return True
    return isinstance(exc, DBAPIError) and exc.connection_invalidated


class BatchHandler:
    def __init__(
        self,
        *,
        registry: TurbineRegistry,
        insert_rows: InsertRows,
        dead_letter: DeadLetter,
        backoff: Backoff,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._registry = registry
        self._insert_rows = insert_rows
        self._dead_letter = dead_letter
        self._backoff = backoff
        self._sleep = sleep
        self._clock = clock
        self.inserted = 0
        self.duplicates = 0
        self.rejected = 0

    async def handle(self, batch: Sequence[Delivery]) -> None:
        if not batch:
            return
        classified = classify_batch([d.body for d in batch], self._registry.context(self._clock()))
        try:
            inserted = await asyncio.to_thread(self._insert_rows, classified.valid_rows)
        except DBAPIError as exc:
            if is_transient_db_error(exc):
                await self._requeue_after_backoff(batch, exc)
                return
            logger.exception("batch insert rejected by database, retrying row by row")
            row_by_row = await self._insert_row_by_row(batch, classified)
            if row_by_row is None:
                return
            inserted = row_by_row

        for rejected in classified.rejected:
            logger.error("invalid telemetry message dead-lettered: %s", rejected.reason)
            await self._dead_letter(batch[rejected.index].body, rejected.reason)

        await batch[-1].ack(multiple=True)
        self._backoff.reset()
        self.inserted += inserted
        self.duplicates += len(batch) - len(classified.rejected) - inserted
        self.rejected += len(classified.rejected)

    async def _requeue_after_backoff(self, batch: Sequence[Delivery], exc: BaseException) -> None:
        delay = self._backoff.next_delay()
        logger.warning(
            "database unavailable (%s); requeueing %d messages, retry in %.1fs",
            type(exc).__name__,
            len(batch),
            delay,
        )
        await batch[-1].nack(multiple=True, requeue=True)
        await self._sleep(delay)

    async def _insert_row_by_row(
        self, batch: Sequence[Delivery], classified: ClassifiedBatch
    ) -> int | None:
        """Returns rows inserted, or None if the batch was requeued (transient error)."""
        inserted = 0
        for row, index in zip(classified.valid_rows, classified.valid_indices, strict=True):
            try:
                inserted += await asyncio.to_thread(self._insert_rows, [row])
            except DBAPIError as exc:
                if is_transient_db_error(exc):
                    await self._requeue_after_backoff(batch, exc)
                    return None
                reason = f"database rejected row: {type(exc.orig).__name__}: {exc.orig}"
                reason = " ".join(reason.split())
                logger.error("valid message rejected by database, dead-lettered: %s", reason)
                await self._dead_letter(batch[index].body, reason)
                self.rejected += 1
        return inserted


async def _collect_batches(
    inbox: "asyncio.Queue[aio_pika.abc.AbstractIncomingMessage]",
    handler: BatchHandler,
    size: int,
    max_wait_s: float,
) -> None:
    loop = asyncio.get_running_loop()
    while True:
        batch = [await inbox.get()]
        deadline = loop.time() + max_wait_s
        while len(batch) < size:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            try:
                batch.append(await asyncio.wait_for(inbox.get(), remaining))
            except TimeoutError:
                break
        try:
            await handler.handle(batch)
        except (aio_pika.exceptions.ChannelInvalidStateError, aio_pika.exceptions.AMQPError):
            # Channel was replaced after a reconnect; unacked messages are redelivered
            logger.warning("channel lost while handling batch of %d, dropping", len(batch))


async def _refresh_loop(registry: TurbineRegistry, interval_s: float) -> None:
    while True:
        await asyncio.sleep(interval_s)
        await asyncio.to_thread(registry.try_refresh)


async def _stats_loop(handler: BatchHandler) -> None:
    while True:
        await asyncio.sleep(STATS_INTERVAL_S)
        logger.info(
            "ingestion totals: inserted=%d duplicates=%d rejected=%d",
            handler.inserted,
            handler.duplicates,
            handler.rejected,
        )


async def run(settings: Settings) -> None:
    engine = make_engine(settings.database_url)
    await asyncio.to_thread(
        wait_for_database,
        engine,
        max_attempts=settings.db_connect_max_attempts,
        initial_backoff_s=settings.db_connect_initial_backoff_s,
        max_backoff_s=settings.db_connect_max_backoff_s,
    )

    def load_turbines() -> Any:
        with engine.connect() as connection:
            return load_turbine_infos(connection)

    late_total = 0

    def insert_rows(rows: Sequence[dict[str, Any]]) -> int:
        nonlocal late_total
        with engine.begin() as connection:
            ids = insert_raw_telemetry(connection, rows)
            # Stored, but their bin is already aggregated and is not redone (C2)
            late = count_samples_in_aggregated_bins(connection, ids, settings.bin_size_s)
        if late:
            late_total += late
            logger.warning(
                "%d late samples for already aggregated bins (stored, not re-aggregated); "
                "total late=%d",
                late,
                late_total,
            )
        return len(ids)

    registry = TurbineRegistry(load_turbines, ValidationLimits.from_settings(settings))
    await asyncio.to_thread(registry.refresh)

    connection = await connect_with_retry(settings)
    try:
        channel = await connection.channel(publisher_confirms=True)
        await channel.set_qos(prefetch_count=settings.ingest_prefetch)
        topology = await declare_topology(channel, settings)

        async def dead_letter(body: bytes, reason: str) -> None:
            await publish_to_dlq(topology.dlx, body, reason, SOURCE)

        handler = BatchHandler(
            registry=registry,
            insert_rows=insert_rows,
            dead_letter=dead_letter,
            backoff=Backoff(
                settings.ingest_retry_initial_backoff_s, settings.ingest_retry_max_backoff_s
            ),
        )
        inbox: asyncio.Queue[aio_pika.abc.AbstractIncomingMessage] = asyncio.Queue()
        await topology.queue.consume(inbox.put)
        logger.info("consuming from %s", settings.amqp_queue)

        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(
                _collect_batches(
                    inbox, handler, settings.ingest_batch_size, settings.ingest_batch_max_wait_s
                )
            )
            tasks.create_task(_refresh_loop(registry, settings.registry_refresh_s))
            tasks.create_task(_stats_loop(handler))
            tasks.create_task(heartbeat_loop(settings.heartbeat_file))
    finally:
        await connection.close()
        engine.dispose()


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    asyncio.run(run(settings))


if __name__ == "__main__":
    main()

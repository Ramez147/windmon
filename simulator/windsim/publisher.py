"""AMQP publisher with publisher confirms and persistent messages.

Declares the same topology as backend/app/ingestion/topology.py; arguments must
stay identical or RabbitMQ rejects the declaration.
"""

import asyncio
import logging

import aio_pika
from aio_pika.abc import AbstractExchange, AbstractRobustConnection

from windsim.config import SimSettings

logger = logging.getLogger(__name__)


class AmqpPublisher:
    def __init__(self, settings: SimSettings) -> None:
        self._settings = settings
        self._connection: AbstractRobustConnection | None = None
        self._exchange: AbstractExchange | None = None

    async def connect(self) -> None:
        s = self._settings
        backoff = 1.0
        for attempt in range(1, s.amqp_connect_max_attempts + 1):
            try:
                self._connection = await aio_pika.connect_robust(s.amqp_url)
                break
            except (ConnectionError, OSError, aio_pika.exceptions.AMQPConnectionError):
                if attempt == s.amqp_connect_max_attempts:
                    raise
                logger.warning("broker not reachable, retrying in %.1fs", backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 10.0)
        assert self._connection is not None
        channel = await self._connection.channel(publisher_confirms=True)
        self._exchange = await channel.declare_exchange(
            s.amqp_exchange, aio_pika.ExchangeType.DIRECT, durable=True
        )
        dlx = await channel.declare_exchange(s.amqp_dlx, aio_pika.ExchangeType.FANOUT, durable=True)
        queue = await channel.declare_queue(
            s.amqp_queue, durable=True, arguments={"x-dead-letter-exchange": s.amqp_dlx}
        )
        dlq = await channel.declare_queue(s.amqp_dlq, durable=True)
        await queue.bind(self._exchange, routing_key=s.amqp_routing_key)
        await dlq.bind(dlx)

    async def publish(self, bodies: list[bytes]) -> None:
        """Publish concurrently; returns once the broker confirmed every message."""
        assert self._exchange is not None, "connect() first"
        exchange, key = self._exchange, self._settings.amqp_routing_key
        await asyncio.gather(
            *(
                exchange.publish(
                    aio_pika.Message(
                        body=body,
                        content_type="application/json",
                        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    ),
                    routing_key=key,
                    mandatory=True,
                )
                for body in bodies
            )
        )

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()

"""AMQP topology (SPEC §4); declared idempotently by every publisher and consumer.

telemetry (direct) --routing key--> telemetry.raw  (durable, DLX = telemetry.dlx)
telemetry.dlx (fanout) -----------> telemetry.dlq  (durable)

The simulator declares the identical topology (simulator/windsim/topology.py);
arguments must stay in sync or RabbitMQ rejects the declaration.
"""

from dataclasses import dataclass

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractExchange, AbstractQueue

from app.core.config import Settings


@dataclass(frozen=True)
class Topology:
    exchange: AbstractExchange
    dlx: AbstractExchange
    queue: AbstractQueue
    dlq: AbstractQueue


async def declare_topology(channel: AbstractChannel, settings: Settings) -> Topology:
    exchange = await channel.declare_exchange(
        settings.amqp_exchange, aio_pika.ExchangeType.DIRECT, durable=True
    )
    dlx = await channel.declare_exchange(
        settings.amqp_dlx, aio_pika.ExchangeType.FANOUT, durable=True
    )
    queue = await channel.declare_queue(
        settings.amqp_queue,
        durable=True,
        arguments={"x-dead-letter-exchange": settings.amqp_dlx},
    )
    dlq = await channel.declare_queue(settings.amqp_dlq, durable=True)
    await queue.bind(exchange, routing_key=settings.amqp_routing_key)
    await dlq.bind(dlx)
    return Topology(exchange=exchange, dlx=dlx, queue=queue, dlq=dlq)

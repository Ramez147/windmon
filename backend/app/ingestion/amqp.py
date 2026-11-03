import asyncio
import logging

import aio_pika
from aio_pika.abc import AbstractExchange, AbstractRobustConnection

from app.core.config import Settings

logger = logging.getLogger(__name__)

ERROR_REASON_HEADER = "x-error-reason"
ERROR_SOURCE_HEADER = "x-error-source"


async def connect_with_retry(settings: Settings) -> AbstractRobustConnection:
    """Initial connect with exponential backoff; afterwards aio-pika reconnects itself."""
    backoff = settings.amqp_connect_initial_backoff_s
    for attempt in range(1, settings.amqp_connect_max_attempts + 1):
        try:
            return await aio_pika.connect_robust(settings.amqp_url)
        except (ConnectionError, OSError, aio_pika.exceptions.AMQPConnectionError):
            if attempt == settings.amqp_connect_max_attempts:
                raise
            logger.warning(
                "broker not reachable (attempt %d/%d), retrying in %.1fs",
                attempt,
                settings.amqp_connect_max_attempts,
                backoff,
            )
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, settings.amqp_connect_max_backoff_s)
    raise RuntimeError("unreachable")


def persistent_json(body: bytes, headers: dict[str, str] | None = None) -> aio_pika.Message:
    return aio_pika.Message(
        body=body,
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        headers=dict(headers or {}),
    )


async def publish_to_dlq(dlx: AbstractExchange, body: bytes, reason: str, source: str) -> None:
    """Dead-letter a rejected message ourselves so the reason travels with it (C4)."""
    message = persistent_json(body, {ERROR_REASON_HEADER: reason, ERROR_SOURCE_HEADER: source})
    await dlx.publish(message, routing_key="", mandatory=True)

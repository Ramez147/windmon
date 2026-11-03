"""GET /pipeline/status: queue depths via the RabbitMQ management API (C5).

If the broker is unreachable the endpoint still answers with the database part
and `broker_available=false` instead of failing with 500.
"""

import logging
from typing import TYPE_CHECKING, Annotated
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import Connection

from app.api.deps import get_connection, get_state
from app.core.config import Settings
from app.repositories import read
from app.schemas.api import PipelineStatus, QueueStatus, TurbinePipeline

if TYPE_CHECKING:
    from app.api.main import AppState

logger = logging.getLogger(__name__)

router = APIRouter(tags=["pipeline"])


async def queue_depths(settings: Settings) -> tuple[dict[str, int], str | None]:
    base = f"http://{settings.rabbitmq_host}:{settings.rabbitmq_management_port}/api/queues"
    vhost = quote(settings.rabbitmq_vhost, safe="")
    depths: dict[str, int] = {}
    try:
        async with httpx.AsyncClient(
            auth=(settings.rabbitmq_user, settings.rabbitmq_password),
            timeout=settings.rabbitmq_management_timeout_s,
        ) as client:
            for name in (settings.amqp_queue, settings.amqp_dlq):
                response = await client.get(f"{base}/{vhost}/{quote(name, safe='')}")
                response.raise_for_status()
                depths[name] = int(response.json().get("messages", 0))
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("RabbitMQ management API not available: %s", exc)
        return depths, f"{type(exc).__name__}: {exc}"
    return depths, None


@router.get("/pipeline/status", response_model=PipelineStatus)
async def pipeline_status(
    state: Annotated["AppState", Depends(get_state)],
    connection: Annotated[Connection, Depends(get_connection)],
) -> PipelineStatus:
    settings = state.settings
    depths, error = await queue_depths(settings)
    return PipelineStatus(
        broker_available=error is None,
        broker_error=error,
        queue=QueueStatus(name=settings.amqp_queue, messages=depths.get(settings.amqp_queue)),
        dead_letter_queue=QueueStatus(
            name=settings.amqp_dlq, messages=depths.get(settings.amqp_dlq)
        ),
        turbines=[
            TurbinePipeline(
                turbine_id=r.id,
                name=r.name,
                latest_bin_at=r.latest_bin_at,
                latest_received_at=r.latest_received_at,
            )
            for r in read.pipeline_turbines(connection)
        ],
    )

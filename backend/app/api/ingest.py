"""POST /api/v1/ingest/telemetry: same validator and queue as the AMQP path (SPEC §4)."""

import logging
from datetime import UTC, datetime

import aio_pika
from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.ingestion.amqp import persistent_json, publish_to_dlq
from app.schemas.telemetry import TelemetryValidationError, validate_telemetry

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ingest"])

SOURCE = "api"

_REQUEST_BODY_DOC = {
    "requestBody": {
        "required": True,
        "description": (
            "Ein Telemetrie-Sample als JSON: turbine_id (UUID), timestamp (ISO-8601 mit "
            "Zeitzone), wind_speed_ms, active_power_kw, pitch_angle_deg, generator_temp_c, "
            "yaw_error_deg, status_flag."
        ),
        "content": {"application/json": {"schema": {"type": "object"}}},
    }
}


@router.post(
    "/ingest/telemetry",
    status_code=status.HTTP_202_ACCEPTED,
    openapi_extra=_REQUEST_BODY_DOC,
    responses={
        202: {"description": "Gültig, in die Queue telemetry.raw publiziert"},
        422: {"description": "Ungültig, mit Fehlergrund in die DLQ geleitet"},
        503: {"description": "Broker nicht erreichbar"},
    },
)
async def ingest_telemetry(request: Request) -> JSONResponse:
    state = request.app.state.windmon
    raw = await request.body()
    try:
        validate_telemetry(raw, state.registry.context(datetime.now(UTC)))
    except TelemetryValidationError as exc:
        logger.error("invalid telemetry via API dead-lettered: %s", exc.reason)
        try:
            await publish_to_dlq(state.topology.dlx, raw, exc.reason, SOURCE)
        except (aio_pika.exceptions.AMQPError, ConnectionError):
            logger.exception("could not dead-letter invalid API message")
        return JSONResponse(status_code=422, content={"detail": exc.errors})

    try:
        await state.topology.exchange.publish(
            persistent_json(raw), routing_key=state.settings.amqp_routing_key, mandatory=True
        )
    except (aio_pika.exceptions.AMQPError, ConnectionError):
        logger.exception("could not publish telemetry from API")
        return JSONResponse(status_code=503, content={"detail": "message broker unavailable"})
    return JSONResponse(status_code=202, content={"status": "accepted"})

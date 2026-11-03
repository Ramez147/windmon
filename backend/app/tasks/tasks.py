"""Celery tasks: thin adapters around app.tasks.aggregation and the repositories."""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from sqlalchemy import Engine

from app.core.config import get_settings
from app.core.db import make_engine
from app.repositories.telemetry import delete_raw_before
from app.tasks.aggregation import aggregate_closed_bins
from app.tasks.analysis import analyze_turbine
from app.tasks.celery_app import (
    TASK_AGGREGATE,
    TASK_ANALYZE,
    TASK_CLEANUP,
    TASK_DIAGNOSE,
    celery_app,
)

logger = logging.getLogger(__name__)


@lru_cache
def _engine() -> Engine:
    # Created lazily inside the (forked) worker process, never in the parent
    return make_engine(get_settings().database_url)


@celery_app.task(name=TASK_AGGREGATE)
def aggregate_closed_bins_task() -> None:
    result = aggregate_closed_bins(_engine(), get_settings())
    if not result.locked:
        logger.info("aggregation already running elsewhere, skipping this trigger")
        return
    for turbine_id, written in result.bins_written.items():
        if written:
            analyze_turbine_task.delay(str(turbine_id))
    if result.total_bins:
        logger.info(
            "aggregated %d bins (%d valid)%s",
            result.total_bins,
            result.valid_bins,
            ", re-triggering for the rest" if result.more_pending else "",
        )
    if result.more_pending:
        # Backfill: continue right away instead of waiting for the next beat
        aggregate_closed_bins_task.delay()


@celery_app.task(name=TASK_ANALYZE)
def analyze_turbine_task(turbine_id: str) -> None:
    result = analyze_turbine(_engine(), get_settings(), uuid.UUID(turbine_id))
    if result.bins:
        logger.info(
            "analysed %d bins of turbine %s (%d assessable, events opened=%d closed=%d)%s",
            result.bins,
            turbine_id,
            result.assessable,
            result.opened,
            result.closed,
            ", re-triggering for the rest" if result.more_pending else "",
        )
    for event_id in result.events_to_diagnose:
        diagnose_event_task.delay(str(event_id))
    if result.more_pending:
        analyze_turbine_task.delay(turbine_id)


@celery_app.task(name=TASK_DIAGNOSE)
def diagnose_event_task(event_id: str) -> None:
    # M6: rule-based diagnostic engine, replaces the event's diagnostic_log rows
    logger.info("diagnosis stub: event %s", uuid.UUID(event_id))


@celery_app.task(name=TASK_CLEANUP)
def cleanup_raw_telemetry_task() -> None:
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(days=settings.raw_retention_days)
    with _engine().begin() as connection:
        deleted = delete_raw_before(connection, cutoff)
    logger.info("retention: deleted %d raw samples older than %s", deleted, cutoff.isoformat())

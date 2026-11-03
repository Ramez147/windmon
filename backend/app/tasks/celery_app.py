"""Celery application: broker = RabbitMQ, no result backend.

Task queues live on their own exchange `windmon.tasks`, separate from the
telemetry exchanges and queues.
- windmon.aggregation  aggregate_closed_bins (non-overlapping via advisory lock)
- windmon.analysis     analyze_turbine (serial per turbine via advisory lock), diagnose_event
- windmon.maintenance  cleanup_raw_telemetry
"""

from datetime import timedelta

from celery import Celery
from celery.schedules import crontab
from kombu.entity import Exchange, Queue

from app.core.config import Settings, get_settings

TASK_EXCHANGE = "windmon.tasks"
QUEUE_AGGREGATION = "windmon.aggregation"
QUEUE_ANALYSIS = "windmon.analysis"
QUEUE_MAINTENANCE = "windmon.maintenance"

TASK_AGGREGATE = "windmon.aggregate_closed_bins"
TASK_ANALYZE = "windmon.analyze_turbine"
TASK_CLEANUP = "windmon.cleanup_raw_telemetry"
TASK_DIAGNOSE = "windmon.diagnose_event"


def _route(queue: str) -> dict[str, str]:
    return {"queue": queue, "exchange": TASK_EXCHANGE, "routing_key": queue}


def create_celery(settings: Settings) -> Celery:
    app = Celery("windmon", broker=settings.amqp_url, include=["app.tasks.tasks"])
    exchange = Exchange(TASK_EXCHANGE, type="direct", durable=True)
    app.conf.update(
        task_queues=[
            Queue(name, exchange, routing_key=name, durable=True)
            for name in (QUEUE_AGGREGATION, QUEUE_ANALYSIS, QUEUE_MAINTENANCE)
        ],
        task_default_queue=QUEUE_AGGREGATION,
        task_default_exchange=TASK_EXCHANGE,
        task_default_routing_key=QUEUE_AGGREGATION,
        task_routes={
            TASK_AGGREGATE: _route(QUEUE_AGGREGATION),
            TASK_ANALYZE: _route(QUEUE_ANALYSIS),
            TASK_DIAGNOSE: _route(QUEUE_ANALYSIS),
            TASK_CLEANUP: _route(QUEUE_MAINTENANCE),
        },
        # No result backend; tasks report through logs and the database
        result_backend=None,
        task_ignore_result=True,
        # Redeliver a task whose worker died mid-run (all tasks are idempotent)
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        broker_connection_retry_on_startup=True,
        task_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        beat_max_loop_interval=5,
        beat_schedule={
            "aggregate-closed-bins": {
                "task": TASK_AGGREGATE,
                "schedule": timedelta(seconds=settings.aggregation_interval_s),
                # a stale trigger is worthless; never let them pile up while workers are down
                "options": {"expires": settings.aggregation_interval_s},
            },
            "cleanup-raw-telemetry": {
                "task": TASK_CLEANUP,
                "schedule": crontab(hour=settings.cleanup_hour_utc, minute=0),
            },
        },
    )
    return app


celery_app = create_celery(get_settings())

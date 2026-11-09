"""FastAPI application (SPEC §6). Run: uvicorn --factory app.api.main:create_app"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI
from sqlalchemy import Engine

from app.api import events, health, ingest, insights, park, pipeline, turbines
from app.core.config import Settings, get_settings
from app.core.db import make_engine, wait_for_database
from app.core.logging import configure_logging
from app.ingestion.amqp import connect_with_retry
from app.ingestion.registry import TurbineRegistry
from app.ingestion.topology import Topology, declare_topology
from app.repositories.turbines import load_turbine_infos
from app.schemas.telemetry import ValidationLimits

logger = logging.getLogger(__name__)


@dataclass
class AppState:
    settings: Settings
    registry: TurbineRegistry
    topology: Topology
    engine: Engine


async def _refresh_loop(registry: TurbineRegistry, interval_s: float) -> None:
    while True:
        await asyncio.sleep(interval_s)
        await asyncio.to_thread(registry.try_refresh)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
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

        registry = TurbineRegistry(load_turbines, ValidationLimits.from_settings(settings))
        await asyncio.to_thread(registry.refresh)

        connection = await connect_with_retry(settings)
        channel = await connection.channel(publisher_confirms=True)
        topology = await declare_topology(channel, settings)
        app.state.windmon = AppState(
            settings=settings, registry=registry, topology=topology, engine=engine
        )
        refresher = asyncio.create_task(_refresh_loop(registry, settings.registry_refresh_s))
        try:
            yield
        finally:
            refresher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await refresher
            await connection.close()
            engine.dispose()

    app = FastAPI(
        title="WindMon API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(ingest.router, prefix="/api/v1")
    app.include_router(turbines.router, prefix="/api/v1")
    app.include_router(events.router, prefix="/api/v1")
    app.include_router(pipeline.router, prefix="/api/v1")
    app.include_router(park.router, prefix="/api/v1")
    app.include_router(insights.router, prefix="/api/v1")
    return app

"""Fixtures for tests against a real PostgreSQL (and RabbitMQ, see test_ingestion.py).

Each test session migrates a fresh, throwaway database; every schema test runs
inside a transaction that is rolled back.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from alembic import command
from pydantic import ValidationError
from sqlalchemy import Connection, Engine, create_engine, text

from app.core.config import Settings
from app.migrate import alembic_config
from app.seed.loader import SeedResult, seed_database


@pytest.fixture(scope="session")
def settings() -> Settings:
    try:
        return Settings()
    except ValidationError:
        pytest.skip("POSTGRES_* / RABBITMQ_* environment not configured")


@contextmanager
def temporary_database(settings: Settings) -> Iterator[Settings]:
    """Create an empty database next to the configured one; yields settings pointing to it."""
    name = f"{settings.postgres_db}_test_{uuid.uuid4().hex[:8]}"
    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        yield settings.model_copy(update={"postgres_db": name})
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture(scope="session")
def db_settings(settings: Settings) -> Iterator[Settings]:
    """Settings for a migrated (not yet seeded) throwaway database."""
    with temporary_database(settings) as db:
        command.upgrade(alembic_config(db.database_url), "head")
        yield db


@pytest.fixture(scope="session")
def database_url(db_settings: Settings) -> str:
    return db_settings.database_url


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    engine = create_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def first_seed(engine: Engine, settings: Settings) -> SeedResult:
    with engine.begin() as connection:
        return seed_database(connection, settings.seed_dir)


@pytest.fixture
def conn(engine: Engine, first_seed: SeedResult) -> Iterator[Connection]:
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()

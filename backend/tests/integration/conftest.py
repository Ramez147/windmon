"""Fixtures for tests against a real PostgreSQL.

Each test session migrates a fresh, throwaway database; every test runs inside a
transaction that is rolled back.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from alembic import command
from pydantic import ValidationError
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import Settings
from app.migrate import alembic_config
from app.seed.loader import SeedResult, seed_database


@pytest.fixture(scope="session")
def settings() -> Settings:
    try:
        return Settings()
    except ValidationError:
        pytest.skip("POSTGRES_* environment not configured")


@contextmanager
def temporary_database(settings: Settings) -> Iterator[str]:
    """Create an empty database next to the configured one and drop it afterwards."""
    name = f"{settings.postgres_db}_test_{uuid.uuid4().hex[:8]}"
    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        yield (
            make_url(settings.database_url).set(database=name).render_as_string(hide_password=False)
        )
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture(scope="session")
def database_url(settings: Settings) -> Iterator[str]:
    with temporary_database(settings) as url:
        command.upgrade(alembic_config(url), "head")
        yield url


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

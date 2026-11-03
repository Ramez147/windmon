"""Entrypoint of the one-shot `migrate` service: wait for DB, migrate to head, seed."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import Settings, get_settings
from app.core.db import make_engine, wait_for_database
from app.core.logging import configure_logging
from app.seed.loader import seed_database

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

logger = logging.getLogger(__name__)


def alembic_config(database_url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    # ConfigParser interpolation: escape % from URL-encoded credentials
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    config.attributes["configure_logger"] = False
    return config


def run(settings: Settings) -> None:
    engine = make_engine(settings.database_url)
    try:
        wait_for_database(
            engine,
            max_attempts=settings.db_connect_max_attempts,
            initial_backoff_s=settings.db_connect_initial_backoff_s,
            max_backoff_s=settings.db_connect_max_backoff_s,
        )
        logger.info("running migrations")
        command.upgrade(alembic_config(settings.database_url), "head")
        with engine.begin() as connection:
            seed_database(connection, settings.seed_dir, settings.sim_turbine_count)
    finally:
        engine.dispose()


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    run(settings)


if __name__ == "__main__":
    main()

import logging
import time

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import OperationalError

logger = logging.getLogger(__name__)


def make_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True)


def wait_for_database(
    engine: Engine, *, max_attempts: int, initial_backoff_s: float, max_backoff_s: float
) -> None:
    """Block until the database answers, retrying with exponential backoff."""
    backoff = initial_backoff_s
    for attempt in range(1, max_attempts + 1):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return
        except OperationalError:
            if attempt == max_attempts:
                raise
            logger.warning(
                "database not reachable (attempt %d/%d), retrying in %.1fs",
                attempt,
                max_attempts,
                backoff,
            )
            time.sleep(backoff)
            backoff = min(backoff * 2, max_backoff_s)

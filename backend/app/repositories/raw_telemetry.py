import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection
from sqlalchemy.dialects.postgresql import insert

from app.models import RawTelemetry

# One statement compiled once and executed as executemany ("insertmanyvalues").
# Measured ~2x faster than a freshly built multi-row VALUES insert per batch.
_INSERT = (
    insert(RawTelemetry)
    .on_conflict_do_nothing(index_elements=["turbine_id", "timestamp"])
    .returning(RawTelemetry.id)
)


def insert_raw_telemetry(connection: Connection, rows: Sequence[dict[str, Any]]) -> list[uuid.UUID]:
    """Batch insert, idempotent on (turbine_id, timestamp); returns ids of inserted rows."""
    if not rows:
        return []
    return list(connection.execute(_INSERT, list(rows)).scalars())

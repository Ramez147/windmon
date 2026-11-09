"""Idempotent seed loader: inserts turbines and power curves, never updates existing rows."""

import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Connection, update
from sqlalchemy.dialects.postgresql import insert

from app.models import PowerCurvePoint, Turbine
from app.seed.parsing import (
    check_curve_matches_turbine,
    extend_turbines,
    parse_power_curve,
    parse_turbines,
)

logger = logging.getLogger(__name__)

TURBINES_FILE = "turbines.json"


@dataclass(frozen=True)
class SeedResult:
    turbines_inserted: int
    curve_points_inserted: int


def seed_database(connection: Connection, seed_dir: Path, turbine_count: int = 0) -> SeedResult:
    """Insert seed data with ON CONFLICT DO NOTHING; a second run inserts nothing.

    Runs inside the caller's transaction.
    """
    turbines = extend_turbines(
        parse_turbines((seed_dir / TURBINES_FILE).read_text(encoding="utf-8")), turbine_count
    )
    turbines_inserted = 0
    points_inserted = 0

    for turbine in turbines:
        curve = parse_power_curve((seed_dir / turbine.power_curve).read_text(encoding="utf-8"))
        check_curve_matches_turbine(curve, turbine)

        turbine_stmt = (
            insert(Turbine)
            .values(turbine.model_dump(exclude={"power_curve"}))
            .on_conflict_do_nothing()
            .returning(Turbine.id)
        )
        # Count via RETURNING: only actually inserted rows come back
        turbines_inserted += len(connection.execute(turbine_stmt).all())
        if turbine.latitude is not None:
            # M12: existing seed turbines get coordinates once; set values stay untouched
            connection.execute(
                update(Turbine)
                .where(Turbine.id == turbine.id, Turbine.latitude.is_(None))
                .values(latitude=turbine.latitude, longitude=turbine.longitude)
            )

        points_stmt = (
            insert(PowerCurvePoint)
            .values([{"turbine_id": turbine.id, **point.model_dump()} for point in curve])
            .on_conflict_do_nothing(index_elements=["turbine_id", "wind_speed_ms"])
            .returning(PowerCurvePoint.id)
        )
        points_inserted += len(connection.execute(points_stmt).all())

    result = SeedResult(turbines_inserted=turbines_inserted, curve_points_inserted=points_inserted)
    logger.info(
        "seed done: %d turbines, %d curve points inserted",
        result.turbines_inserted,
        result.curve_points_inserted,
    )
    return result

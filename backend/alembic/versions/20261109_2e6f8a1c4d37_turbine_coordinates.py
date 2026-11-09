"""turbine coordinates: latitude and longitude, WGS84 (M12)

Revision ID: 2e6f8a1c4d37
Revises: 7c3a9e5d2b14
Create Date: 2026-11-08 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2e6f8a1c4d37"
down_revision: str | None = "7c3a9e5d2b14"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("turbine", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("turbine", sa.Column("longitude", sa.Float(), nullable=True))
    op.create_check_constraint(
        "coordinates_complete", "turbine", "(latitude IS NULL) = (longitude IS NULL)"
    )
    op.create_check_constraint("latitude_range", "turbine", "latitude BETWEEN -90 AND 90")
    op.create_check_constraint("longitude_range", "turbine", "longitude BETWEEN -180 AND 180")


def downgrade() -> None:
    for name in ("longitude_range", "latitude_range", "coordinates_complete"):
        op.drop_constraint(name, "turbine", type_="check")
    op.drop_column("turbine", "longitude")
    op.drop_column("turbine", "latitude")

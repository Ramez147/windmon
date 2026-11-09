"""optional SCADA quantities: wind direction, rotor speed, ambient temperature (M10)

Revision ID: 4b8e2f1c6a90
Revises: 9d2f4b7e1a63
Create Date: 2026-11-08 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4b8e2f1c6a90"
down_revision: str | None = "9d2f4b7e1a63"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("raw_telemetry", "telemetry_data")
COLUMNS = ("wind_direction_deg", "rotor_speed_rpm", "ambient_temp_c")


def upgrade() -> None:
    for table in TABLES:
        for column in COLUMNS:
            op.add_column(table, sa.Column(column, sa.Float(), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        for column in reversed(COLUMNS):
            op.drop_column(table, column)

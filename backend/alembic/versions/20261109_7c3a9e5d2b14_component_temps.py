"""component temperatures: main bearing and gearbox oil (M11)

Revision ID: 7c3a9e5d2b14
Revises: 4b8e2f1c6a90
Create Date: 2026-11-08 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7c3a9e5d2b14"
down_revision: str | None = "4b8e2f1c6a90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("raw_telemetry", "telemetry_data")
COLUMNS = ("main_bearing_temp_c", "gearbox_oil_temp_c")


def upgrade() -> None:
    for table in TABLES:
        for column in COLUMNS:
            op.add_column(table, sa.Column(column, sa.Float(), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        for column in reversed(COLUMNS):
            op.drop_column(table, column)

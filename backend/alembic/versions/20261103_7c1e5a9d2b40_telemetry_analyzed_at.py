"""telemetry_data.analyzed_at for the power curve analysis (M5)

Revision ID: 7c1e5a9d2b40
Revises: 3559814b6653
Create Date: 2026-11-03 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7c1e5a9d2b40"
down_revision: str | None = "3559814b6653"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "telemetry_data", sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        "ix_telemetry_data_unanalyzed",
        "telemetry_data",
        ["turbine_id", "timestamp"],
        unique=False,
        postgresql_where=sa.text("analyzed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_telemetry_data_unanalyzed",
        table_name="telemetry_data",
        postgresql_where=sa.text("analyzed_at IS NULL"),
    )
    op.drop_column("telemetry_data", "analyzed_at")

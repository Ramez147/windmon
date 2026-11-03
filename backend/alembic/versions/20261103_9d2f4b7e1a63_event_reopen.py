"""underperformance_event.reopen_count and closed_stale (M6c merge rule)

Revision ID: 9d2f4b7e1a63
Revises: 7c1e5a9d2b40
Create Date: 2026-11-03 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9d2f4b7e1a63"
down_revision: str | None = "7c1e5a9d2b40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "underperformance_event",
        sa.Column("reopen_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "underperformance_event",
        sa.Column("closed_stale", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("underperformance_event", "closed_stale")
    op.drop_column("underperformance_event", "reopen_count")

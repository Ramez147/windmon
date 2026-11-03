"""initial schema

Revision ID: 3559814b6653
Revises:
Create Date: 2026-11-03 12:46:41.164382
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3559814b6653"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "turbine",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("cut_in_speed_ms", sa.Float(), server_default="3.0", nullable=False),
        sa.Column("cut_out_speed_ms", sa.Float(), server_default="25.0", nullable=False),
        sa.Column("rated_power_kw", sa.Float(), nullable=False),
        sa.CheckConstraint(
            "cut_in_speed_ms < cut_out_speed_ms", name=op.f("ck_turbine_cut_in_below_cut_out")
        ),
        sa.CheckConstraint("rated_power_kw > 0", name=op.f("ck_turbine_rated_power_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_turbine")),
        sa.UniqueConstraint("name", name=op.f("uq_turbine_name")),
    )
    op.create_table(
        "power_curve_point",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("turbine_id", sa.Uuid(), nullable=False),
        sa.Column("wind_speed_ms", sa.Float(), nullable=False),
        sa.Column("power_kw", sa.Float(), nullable=False),
        sa.CheckConstraint("power_kw >= 0", name=op.f("ck_power_curve_point_power_non_negative")),
        sa.CheckConstraint(
            "wind_speed_ms >= 0", name=op.f("ck_power_curve_point_wind_speed_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["turbine_id"],
            ["turbine.id"],
            name=op.f("fk_power_curve_point_turbine_id_turbine"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_power_curve_point")),
        sa.UniqueConstraint(
            "turbine_id",
            "wind_speed_ms",
            name=op.f("uq_power_curve_point_turbine_id_wind_speed_ms"),
        ),
    )
    op.create_table(
        "raw_telemetry",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("turbine_id", sa.Uuid(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("wind_speed_ms", sa.Float(), nullable=False),
        sa.Column("active_power_kw", sa.Float(), nullable=False),
        sa.Column("pitch_angle_deg", sa.Float(), nullable=False),
        sa.Column("generator_temp_c", sa.Float(), nullable=False),
        sa.Column("yaw_error_deg", sa.Float(), nullable=False),
        sa.Column(
            "status_flag",
            sa.Enum(
                "OPERATING",
                "STOPPED",
                "MAINTENANCE",
                "CURTAILED",
                "FAULT",
                name="status_flag",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["turbine_id"], ["turbine.id"], name=op.f("fk_raw_telemetry_turbine_id_turbine")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_raw_telemetry")),
        sa.UniqueConstraint(
            "turbine_id", "timestamp", name=op.f("uq_raw_telemetry_turbine_id_timestamp")
        ),
    )
    op.create_table(
        "telemetry_data",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("turbine_id", sa.Uuid(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("wind_speed_ms", sa.Float(), nullable=False),
        sa.Column("active_power_kw", sa.Float(), nullable=False),
        sa.Column("pitch_angle_deg", sa.Float(), nullable=False),
        sa.Column("generator_temp_c", sa.Float(), nullable=False),
        sa.Column("yaw_error_deg", sa.Float(), nullable=False),
        sa.Column(
            "status_flag",
            sa.Enum(
                "OPERATING",
                "STOPPED",
                "MAINTENANCE",
                "CURTAILED",
                "FAULT",
                name="status_flag",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("is_valid", sa.Boolean(), nullable=False),
        sa.Column(
            "filter_reason",
            sa.Enum(
                "storm",
                "low_wind",
                "status",
                "fault",
                "insufficient_samples",
                name="filter_reason",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.Column("deviation_pct", sa.Float(), nullable=True),
        sa.CheckConstraint(
            "(is_valid AND filter_reason IS NULL) OR (NOT is_valid AND filter_reason IS NOT NULL)",
            name=op.f("ck_telemetry_data_valid_iff_no_filter_reason"),
        ),
        sa.CheckConstraint(
            "deviation_pct IS NULL OR is_valid",
            name=op.f("ck_telemetry_data_deviation_only_on_valid"),
        ),
        sa.CheckConstraint(
            "sample_count >= 0", name=op.f("ck_telemetry_data_sample_count_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["turbine_id"], ["turbine.id"], name=op.f("fk_telemetry_data_turbine_id_turbine")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_telemetry_data")),
        sa.UniqueConstraint(
            "turbine_id", "timestamp", name=op.f("uq_telemetry_data_turbine_id_timestamp")
        ),
    )
    op.create_table(
        "underperformance_event",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("turbine_id", sa.Uuid(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deviation_pct", sa.Float(), nullable=False),
        sa.Column(
            "severity",
            sa.Enum(
                "low", "medium", "high", name="severity", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "open", "closed", name="event_status", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'open' AND end_time IS NULL) "
            "OR (status = 'closed' AND end_time IS NOT NULL)",
            name=op.f("ck_underperformance_event_open_iff_no_end_time"),
        ),
        sa.CheckConstraint(
            "end_time IS NULL OR end_time >= start_time",
            name=op.f("ck_underperformance_event_end_after_start"),
        ),
        sa.ForeignKeyConstraint(
            ["turbine_id"],
            ["turbine.id"],
            name=op.f("fk_underperformance_event_turbine_id_turbine"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_underperformance_event")),
    )
    op.create_index(
        "ix_underperformance_event_turbine_start",
        "underperformance_event",
        ["turbine_id", "start_time"],
        unique=False,
    )
    op.create_index(
        "uq_underperformance_event_one_open_per_turbine",
        "underperformance_event",
        ["turbine_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_table(
        "diagnostic_log",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("indicator_details", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence_score >= 0 AND confidence_score <= 1",
            name=op.f("ck_diagnostic_log_confidence_in_unit_range"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["underperformance_event.id"],
            name=op.f("fk_diagnostic_log_event_id_underperformance_event"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_diagnostic_log")),
    )
    op.create_index(
        op.f("ix_diagnostic_log_event_id"), "diagnostic_log", ["event_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_diagnostic_log_event_id"), table_name="diagnostic_log")
    op.drop_table("diagnostic_log")
    op.drop_index(
        "uq_underperformance_event_one_open_per_turbine",
        table_name="underperformance_event",
        postgresql_where=sa.text("status = 'open'"),
    )
    op.drop_index("ix_underperformance_event_turbine_start", table_name="underperformance_event")
    op.drop_table("underperformance_event")
    op.drop_table("telemetry_data")
    op.drop_table("raw_telemetry")
    op.drop_table("power_curve_point")
    op.drop_table("turbine")

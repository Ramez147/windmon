import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import FilterReason, StatusFlag
from app.models.base import Base, created_timestamp, str_enum, utc_timestamp, uuid_pk


class RawTelemetry(Base):
    """Validated raw samples, input for the 10-minute aggregation (SPEC §3)."""

    __tablename__ = "raw_telemetry"
    __table_args__ = (UniqueConstraint("turbine_id", "timestamp"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    turbine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("turbine.id"))
    timestamp: Mapped[datetime] = utc_timestamp()
    wind_speed_ms: Mapped[float]
    active_power_kw: Mapped[float]
    pitch_angle_deg: Mapped[float]
    generator_temp_c: Mapped[float]
    yaw_error_deg: Mapped[float]
    status_flag: Mapped[StatusFlag] = mapped_column(str_enum(StatusFlag, "status_flag"))
    # optional SCADA quantities (M10)
    wind_direction_deg: Mapped[float | None]
    rotor_speed_rpm: Mapped[float | None]
    ambient_temp_c: Mapped[float | None]
    # component temperatures (M11)
    main_bearing_temp_c: Mapped[float | None]
    gearbox_oil_temp_c: Mapped[float | None]
    received_at: Mapped[datetime] = created_timestamp()


class TelemetryData(Base):
    """10-minute bin. Every bin is stored, filtered ones with is_valid=false (SPEC §3)."""

    __tablename__ = "telemetry_data"
    __table_args__ = (
        UniqueConstraint("turbine_id", "timestamp"),
        CheckConstraint(
            "(is_valid AND filter_reason IS NULL) OR (NOT is_valid AND filter_reason IS NOT NULL)",
            name="valid_iff_no_filter_reason",
        ),
        CheckConstraint("deviation_pct IS NULL OR is_valid", name="deviation_only_on_valid"),
        CheckConstraint("sample_count >= 0", name="sample_count_non_negative"),
        # pending analysis work per turbine (analyze_turbine catch-up)
        Index(
            "ix_telemetry_data_unanalyzed",
            "turbine_id",
            "timestamp",
            postgresql_where=text("analyzed_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    turbine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("turbine.id"))
    timestamp: Mapped[datetime] = utc_timestamp()
    wind_speed_ms: Mapped[float]
    active_power_kw: Mapped[float]
    pitch_angle_deg: Mapped[float]
    generator_temp_c: Mapped[float]
    yaw_error_deg: Mapped[float]
    status_flag: Mapped[StatusFlag] = mapped_column(str_enum(StatusFlag, "status_flag"))
    sample_count: Mapped[int]
    is_valid: Mapped[bool]
    filter_reason: Mapped[FilterReason | None] = mapped_column(
        str_enum(FilterReason, "filter_reason")
    )
    deviation_pct: Mapped[float | None]
    # optional SCADA quantities (M10), NULL when no sample of the bin carried them
    wind_direction_deg: Mapped[float | None]
    rotor_speed_rpm: Mapped[float | None]
    ambient_temp_c: Mapped[float | None]
    # component temperatures (M11)
    main_bearing_temp_c: Mapped[float | None]
    gearbox_oil_temp_c: Mapped[float | None]
    # set by the power curve analysis (M5); NULL = not analysed yet
    analyzed_at: Mapped[datetime | None] = utc_timestamp(nullable=True)

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import EventStatus, Severity
from app.models.base import Base, created_timestamp, str_enum, utc_timestamp, uuid_pk


class UnderperformanceEvent(Base):
    """At most one open event per turbine; deviation_pct is the running maximum (SPEC §3)."""

    __tablename__ = "underperformance_event"
    __table_args__ = (
        CheckConstraint(
            "(status = 'open' AND end_time IS NULL) "
            "OR (status = 'closed' AND end_time IS NOT NULL)",
            name="open_iff_no_end_time",
        ),
        CheckConstraint("end_time IS NULL OR end_time >= start_time", name="end_after_start"),
        Index(
            "uq_underperformance_event_one_open_per_turbine",
            "turbine_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_underperformance_event_turbine_start", "turbine_id", "start_time"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    turbine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("turbine.id"))
    start_time: Mapped[datetime] = utc_timestamp()
    end_time: Mapped[datetime | None] = utc_timestamp(nullable=True)
    deviation_pct: Mapped[float]
    severity: Mapped[Severity] = mapped_column(str_enum(Severity, "severity"))
    status: Mapped[EventStatus] = mapped_column(str_enum(EventStatus, "event_status"))
    # how often the event was closed and reopened within EVENT_MERGE_GAP_HOURS
    reopen_count: Mapped[int] = mapped_column(default=0, server_default="0")
    # closed after EVENT_STALE_CLOSE_HOURS without assessable bins: never reopened
    closed_stale: Mapped[bool] = mapped_column(default=False, server_default="false")


class DiagnosticLog(Base):
    """Explained root cause for an event; replaced as a whole on every re-diagnosis (SPEC §3)."""

    __tablename__ = "diagnostic_log"
    __table_args__ = (
        CheckConstraint(
            "confidence_score >= 0 AND confidence_score <= 1", name="confidence_in_unit_range"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("underperformance_event.id", ondelete="CASCADE"), index=True
    )
    root_cause: Mapped[str] = mapped_column(Text)
    confidence_score: Mapped[float]
    indicator_details: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_timestamp()

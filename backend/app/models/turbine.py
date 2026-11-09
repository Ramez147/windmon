import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, uuid_pk


class Turbine(Base):
    __tablename__ = "turbine"
    __table_args__ = (
        CheckConstraint("cut_in_speed_ms < cut_out_speed_ms", name="cut_in_below_cut_out"),
        CheckConstraint("rated_power_kw > 0", name="rated_power_positive"),
        # WGS84 coordinates (M12): both or none, valid ranges
        CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name="coordinates_complete"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), unique=True)
    location: Mapped[str] = mapped_column(String(200))
    cut_in_speed_ms: Mapped[float] = mapped_column(default=3.0, server_default="3.0")
    cut_out_speed_ms: Mapped[float] = mapped_column(default=25.0, server_default="25.0")
    rated_power_kw: Mapped[float]
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]


class PowerCurvePoint(Base):
    """Reference (expected) power curve support point (SPEC §3)."""

    __tablename__ = "power_curve_point"
    __table_args__ = (
        UniqueConstraint("turbine_id", "wind_speed_ms"),
        CheckConstraint("wind_speed_ms >= 0", name="wind_speed_non_negative"),
        CheckConstraint("power_kw >= 0", name="power_non_negative"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    turbine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("turbine.id", ondelete="CASCADE"))
    wind_speed_ms: Mapped[float]
    power_kw: Mapped[float]

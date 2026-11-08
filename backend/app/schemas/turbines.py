"""Turbine master data for `POST/GET /api/v1/turbines/...` (SPEC §6, M9).

Pure: the rules are the seed rules (`app.seed.parsing`), so a turbine created via the
API is accepted by the analyzer exactly like a seeded one.
"""

import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.seed.parsing import (
    CurvePoint,
    Latitude,
    Longitude,
    check_coordinates,
    check_curve_ends_at_rated,
    check_curve_shape,
)


class TurbineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100, examples=["T5"])
    location: str = Field(min_length=1, max_length=200, examples=["Windpark Nord, Standort 5"])
    cut_in_speed_ms: float = Field(ge=0, allow_inf_nan=False, examples=[3.0])
    cut_out_speed_ms: float = Field(gt=0, allow_inf_nan=False, examples=[25.0])
    rated_power_kw: float = Field(gt=0, allow_inf_nan=False, examples=[2000.0])
    latitude: Latitude = Field(
        default=None, description="WGS84, nur mit longitude", examples=[54.06]
    )
    longitude: Longitude = Field(
        default=None, description="WGS84, nur mit latitude", examples=[8.98]
    )
    power_curve: list[CurvePoint] = Field(
        description=(
            "Soll-Kennlinie, Windgeschwindigkeit streng steigend, endet bei der Nennleistung"
        )
    )

    @model_validator(mode="after")
    def _consistent(self) -> "TurbineCreate":
        if self.cut_in_speed_ms >= self.cut_out_speed_ms:
            raise ValueError("cut_in_speed_ms must be below cut_out_speed_ms")
        check_coordinates(self.latitude, self.longitude)
        check_curve_shape(self.power_curve)
        check_curve_ends_at_rated(self.power_curve, self.rated_power_kw, self.name)
        return self


class TurbinePosition(BaseModel):
    """`PUT /turbines/{id}/position` (M12): both values, or both null to remove the position."""

    model_config = ConfigDict(extra="forbid")

    latitude: Latitude = Field(description="WGS84; null (mit longitude) entfernt")
    longitude: Longitude = Field(description="WGS84; null (mit latitude) entfernt")

    @model_validator(mode="after")
    def _pair(self) -> "TurbinePosition":
        check_coordinates(self.latitude, self.longitude)
        return self


class TurbineDetail(BaseModel):
    id: uuid.UUID
    name: str
    location: str
    cut_in_speed_ms: float
    cut_out_speed_ms: float
    rated_power_kw: float
    latitude: float | None
    longitude: float | None
    power_curve: list[CurvePoint]

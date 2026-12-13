"""Request and response contracts for the what-if service simulator."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_FACILITIES = 5


class FacilityInput(BaseModel):
    """One hypothetical service placed by the visitor."""

    model_config = ConfigDict(extra="forbid")

    category: str = Field(min_length=1)
    lat: float
    lon: float

    @field_validator("lat")
    @classmethod
    def _finite_lat(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Latitude must be a finite number.")
        if not -90.0 <= value <= 90.0:
            raise ValueError("Latitude must be between -90 and 90.")
        return value

    @field_validator("lon")
    @classmethod
    def _finite_lon(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Longitude must be a finite number.")
        if not -180.0 <= value <= 180.0:
            raise ValueError("Longitude must be between -180 and 180.")
        return value


class SimulationRequest(BaseModel):
    """Body of ``POST /api/v1/areas/{area_id}/simulate``."""

    model_config = ConfigDict(extra="forbid")

    facilities: list[FacilityInput] = Field(min_length=1, max_length=MAX_FACILITIES)


class ResidentsMeasure(BaseModel):
    """Residents affected by one access measure."""

    residents: float
    pct: float


class BeforeAfter(BaseModel):
    before: ResidentsMeasure
    after: ResidentsMeasure


class CategoryImpact(BaseModel):
    """Residents who can reach at least one service of this kind within 15 minutes."""

    category: str
    residents_within_15_min_before: float
    residents_within_15_min_after: float
    additional_residents: float
    hypothetical: bool


class SimulationResponse(BaseModel):
    """Before/after access metrics plus the improved-locations GeoJSON."""

    area_id: str
    name: str
    method: str
    facilities: list[FacilityInput]
    hypothetical_categories: list[str]
    affected_categories: list[str]
    within_5_min: BeforeAfter
    within_10_min: BeforeAfter
    within_15_min: BeforeAfter
    no_service_15_min: BeforeAfter
    limited_access: BeforeAfter
    by_category: list[CategoryImpact]
    beneficiaries: dict[str, Any]
    metadata: dict[str, Any]

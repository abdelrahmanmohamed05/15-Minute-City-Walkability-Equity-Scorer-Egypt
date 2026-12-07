"""Shared Pydantic schemas for health, warnings, and API errors."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Consistent public error payload without internal paths or stack traces."""

    error_code: str
    message: str
    detail: str | None = None


class DataQualityWarning(BaseModel):
    """Structured data-quality or methodological caveat."""

    code: str
    severity: Literal["info", "warning", "high"]
    message: str
    affected_area: str | None = None
    affected_metric: str | None = None


class DatasetAvailability(BaseModel):
    """Availability status of processed datasets for health and area checks."""

    boundaries: bool = False
    accessibility: bool = False
    walkability: bool = False
    equity: bool = False
    isochrones: bool = False


class HealthResponse(BaseModel):
    """API liveness and processed-dataset readiness response."""

    status: str
    service: str
    version: str
    environment: str
    datasets_accessible: bool = Field(
        description="True when processed datasets for all active pilot areas are accessible."
    )
    active_areas_ready: list[str] = Field(default_factory=list)
    missing_datasets: list[str] = Field(default_factory=list)

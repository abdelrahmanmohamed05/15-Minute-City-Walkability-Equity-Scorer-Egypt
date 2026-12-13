"""Pydantic response schemas for study areas, walkability, accessibility, equity, and layers."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import DataQualityWarning, DatasetAvailability


class AreaSummary(BaseModel):
    """Summary metadata for a configured study area."""

    area_id: str
    name: str
    arabic_name: str = ""
    governorate: str
    country: str = "Egypt"
    admin_level: str
    admin_definition: str
    source_pcodes: list[str] = Field(default_factory=list)
    boundary_status: str
    is_active: bool
    area_sqkm: float | None = Field(default=None, description="Verified area in square kilometers (EPSG:32636).")
    data_availability: DatasetAvailability


class AreaListResponse(BaseModel):
    """List of all configured study areas."""

    count: int
    areas: list[AreaSummary]


class SpatialLayerMetadata(BaseModel):
    """Metadata for an available spatial layer exposed as GeoJSON."""

    layer_name: str
    description: str
    geometry_type: str
    crs: str = "EPSG:4326"
    feature_count: int | None = None
    available: bool


class SpatialLayerListResponse(BaseModel):
    """Available spatial layers for a study area."""

    area_id: str
    layers: list[SpatialLayerMetadata]


class WalkabilityResponse(BaseModel):
    """Phase 4 origin-level walkability summary and dimension breakdown (0-100 scale)."""

    area_id: str
    name: str
    governorate: str
    unit: str = "score_0_to_100_unweighted_origin_grid"
    total_origins: int
    complete_score_origins: int
    incomplete_score_origins: int
    score_completeness_pct: float
    mean_walkability_score: float | None = None
    median_walkability_score: float | None = None
    std_walkability_score: float | None = None
    min_walkability_score: float | None = None
    max_walkability_score: float | None = None
    dimension_averages: dict[str, float | None]
    classification_distribution: dict[str, int]
    dimension_weights: dict[str, float]
    infrastructure_excluded_from_composite: bool = True
    infrastructure_diagnostic: dict[str, Any] = Field(default_factory=dict)
    warnings: list[DataQualityWarning] = Field(default_factory=list)


class AccessibilityResponse(BaseModel):
    """Phase 3 network-based pedestrian accessibility summary."""

    area_id: str
    name: str
    walking_speed_kmh: float
    thresholds_min: list[int]
    total_origins: int
    valid_origins: int
    origins_with_no_reachable_services: int
    avg_reachable_pois_cumulative: dict[str, float]
    by_category: dict[str, dict[str, Any]]
    sensitivity_excluding_duplicate_candidates: dict[str, Any] | None = None
    poi_snapping_summary: dict[str, Any] = Field(default_factory=dict)
    warnings: list[DataQualityWarning] = Field(default_factory=list)


class EquityResponse(BaseModel):
    """Phase 5 spatial equity, population allocation, and inequality metrics."""

    area_id: str
    name: str
    admin_definition: str
    population_source: str
    population_reference_year: int
    total_boundary_population: float
    valid_allocated_population: float
    unassigned_population: float
    unassigned_population_pct: float
    population_weighted_walkability_score: float | None = None
    unweighted_origin_walkability_score: float | None = None
    score_population_coverage_pct: float
    population_weighted_accessibility_score: float | None = None
    population_weighted_reachable_pois: dict[str, float]
    population_coverage: dict[str, dict[str, Any]]
    gini_accessibility_score: float | None = None
    gini_reachable_pois_15m: float | None = None
    standard_theil_t: float | None = Field(
        default=None,
        description="Standard population-weighted Theil T across all valid observations including zero-access population.",
    )
    theil_positive_access_only: float | None = Field(
        default=None,
        description="Conditional diagnostic Theil T computed strictly over positive-access observations (v_i > 0).",
    )
    zero_access_population: float
    zero_access_population_pct: float
    low_accessibility_population: float | None = None
    low_accessibility_population_pct: float | None = None
    atkinson_eps_0_5: float | None = None
    atkinson_eps_1_0: float | None = None
    quantile_gap_accessibility_20pct: dict[str, float | None] = Field(default_factory=dict)
    underserved_scenarios: dict[str, dict[str, Any]] = Field(default_factory=dict)
    warnings: list[DataQualityWarning] = Field(default_factory=list)


class AreaOverviewResponse(BaseModel):
    """Unified overview combining area metadata, walkability, accessibility, equity, layers, and warnings."""

    area: AreaSummary
    walkability: dict[str, Any]
    accessibility: dict[str, Any]
    population: dict[str, Any]
    equity: dict[str, Any]
    sparse_categories: list[str] = Field(
        default_factory=list,
        description=(
            "Service categories with no mapped POI inside the study area. They have no "
            "meaningful accessibility value and are presented as 'not enough data' rather than zero."
        ),
    )
    available_layers: list[SpatialLayerMetadata]
    warnings: list[DataQualityWarning] = Field(default_factory=list)

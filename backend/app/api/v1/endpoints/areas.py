"""Area-level walkability, accessibility, equity, and spatial layer endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.schemas.areas import (
    AccessibilityResponse,
    AreaListResponse,
    AreaOverviewResponse,
    EquityResponse,
    SpatialLayerListResponse,
    WalkabilityResponse,
)
from app.schemas.common import ErrorResponse
from app.services.data_loader import DataService, get_data_service

router = APIRouter(prefix="/areas", tags=["areas"])

_COMMON_ERROR_RESPONSES = {
    404: {"model": ErrorResponse, "description": "Study area or layer not found."},
    409: {"model": ErrorResponse, "description": "Study area is pending boundary acquisition."},
    503: {"model": ErrorResponse, "description": "Required processed dataset is missing or unreadable."},
}


@router.get("", response_model=AreaListResponse)
def list_areas(service: DataService = Depends(get_data_service)) -> AreaListResponse:
    """List all configured Egyptian study areas and their pipeline readiness."""
    areas = service.list_areas()
    return AreaListResponse(count=len(areas), areas=areas)


@router.get(
    "/{area_id}/overview",
    response_model=AreaOverviewResponse,
    responses=_COMMON_ERROR_RESPONSES,
)
def get_area_overview(
    area_id: str,
    service: DataService = Depends(get_data_service),
) -> AreaOverviewResponse:
    """Return unified Phase 3-5 overview, data coverage, warnings, and available layers."""
    return service.get_area_overview(area_id)


@router.get(
    "/{area_id}/walkability",
    response_model=WalkabilityResponse,
    responses=_COMMON_ERROR_RESPONSES,
)
def get_area_walkability(
    area_id: str,
    service: DataService = Depends(get_data_service),
) -> WalkabilityResponse:
    """Return Phase 4 walkability composite score, dimensions, and diagnostics."""
    return service.get_walkability(area_id)


@router.get(
    "/{area_id}/accessibility",
    response_model=AccessibilityResponse,
    responses=_COMMON_ERROR_RESPONSES,
)
def get_area_accessibility(
    area_id: str,
    service: DataService = Depends(get_data_service),
) -> AccessibilityResponse:
    """Return Phase 3 network accessibility summary, category reachability, and snapping stats."""
    return service.get_accessibility(area_id)


@router.get(
    "/{area_id}/equity",
    response_model=EquityResponse,
    responses=_COMMON_ERROR_RESPONSES,
)
def get_area_equity(
    area_id: str,
    service: DataService = Depends(get_data_service),
) -> EquityResponse:
    """Return Phase 5 spatial equity metrics, inequality indices, and underserved scenarios."""
    return service.get_equity(area_id)


@router.get(
    "/{area_id}/layers",
    response_model=SpatialLayerListResponse,
    responses=_COMMON_ERROR_RESPONSES,
)
def list_area_layers(
    area_id: str,
    service: DataService = Depends(get_data_service),
) -> SpatialLayerListResponse:
    """List available EPSG:4326 spatial layers for a study area."""
    layers = service.list_layers(area_id)
    return SpatialLayerListResponse(area_id=area_id, layers=layers)


@router.get(
    "/{area_id}/layers/{layer_name}",
    responses=_COMMON_ERROR_RESPONSES,
)
def get_area_layer_geojson(
    area_id: str,
    layer_name: str,
    service: DataService = Depends(get_data_service),
) -> dict[str, Any]:
    """Return a GeoJSON FeatureCollection in EPSG:4326 for the requested layer."""
    return service.get_layer_geojson(area_id, layer_name)

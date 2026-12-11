"""Read-only ML artifact endpoints (Phase 9.5.1).

Exposes the existing Phase 8.4/8.5/8.6 (area/profile) and Phase 8.7 (project-level)
machine-learning artifacts through read-only, explicitly typed endpoints. No
frontend integration, no model training, no Walkability Score prediction, and no
new scientific value is produced here.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.schemas.common import ErrorResponse
from app.schemas.ml_api import (
    MLAvailabilityResponse,
    MLClustersResponse,
    MLExplainabilityResponse,
    MLSupervisedFeasibilityResponse,
    MLValidationResponse,
)
from app.services.ml_api_service import MLAPIService, get_ml_api_service

router = APIRouter(tags=["ml"])

#: Permitted ML profile labels; FastAPI rejects any other value with HTTP 422.
MLProfile = Literal["dimension_level", "indicator_level"]

_ML_ERROR_RESPONSES = {
    404: {"model": ErrorResponse, "description": "Unknown study area or unavailable ML bundle/profile."},
    409: {
        "model": ErrorResponse,
        "description": "Study area is pending boundary, or the ML bundle manifest is incompatible or stale.",
    },
    422: {"model": ErrorResponse, "description": "Invalid profile query value."},
}

_PROJECT_ERROR_RESPONSES = {
    404: {"model": ErrorResponse, "description": "Project-level Phase 8.7 artifacts are unavailable."},
    409: {
        "model": ErrorResponse,
        "description": (
            "Available bundle manifests disagree about the shared project-level Phase 8.7 "
            "artifacts, or a manifest's Phase 8.7 block failed its contract/filesystem check."
        ),
    },
}


@router.get(
    "/areas/{area_id}/ml/availability",
    response_model=MLAvailabilityResponse,
    responses=_ML_ERROR_RESPONSES,
)
def get_ml_availability(
    area_id: str,
    service: MLAPIService = Depends(get_ml_api_service),
) -> MLAvailabilityResponse:
    """Return available ML profiles, bundle validation status and area limitations.

    A profile is only reported as available when its manifest validates successfully.
    """
    return service.get_availability(area_id)


@router.get(
    "/areas/{area_id}/ml/clusters",
    response_model=MLClustersResponse,
    responses=_ML_ERROR_RESPONSES,
)
def get_ml_clusters(
    area_id: str,
    profile: MLProfile = Query(default="dimension_level", description="ML feature profile."),
    service: MLAPIService = Depends(get_ml_api_service),
) -> MLClustersResponse:
    """Return the stored Phase 8.4 exploratory cluster assignments for the profile.

    Cluster labels are an exploratory grouping, not ground truth; origin IDs are
    preserved exactly as stored.
    """
    return service.get_clusters(area_id, profile)


@router.get(
    "/areas/{area_id}/ml/explainability",
    response_model=MLExplainabilityResponse,
    responses=_ML_ERROR_RESPONSES,
)
def get_ml_explainability(
    area_id: str,
    profile: MLProfile = Query(default="dimension_level", description="ML feature profile."),
    service: MLAPIService = Depends(get_ml_api_service),
) -> MLExplainabilityResponse:
    """Return the stored Phase 8.6 explainability outputs for the profile.

    Outputs are descriptive and unsupervised; no new interpretation, ranking or
    score is produced, and stored neutral labels and confidence states are preserved.
    """
    return service.get_explainability(area_id, profile)


@router.get(
    "/areas/{area_id}/ml/validation",
    response_model=MLValidationResponse,
    responses=_ML_ERROR_RESPONSES,
)
def get_ml_validation(
    area_id: str,
    profile: MLProfile = Query(default="dimension_level", description="ML feature profile."),
    service: MLAPIService = Depends(get_ml_api_service),
) -> MLValidationResponse:
    """Return the stored Phase 8.5 spatial-fold validation outputs for the profile.

    Stability metrics describe internal consistency only; they are not presented as
    proof of real-world validity, and infeasible-fold information is preserved.
    """
    return service.get_validation(area_id, profile)


@router.get(
    "/ml/supervised-feasibility",
    response_model=MLSupervisedFeasibilityResponse,
    responses=_PROJECT_ERROR_RESPONSES,
)
def get_ml_supervised_feasibility(
    service: MLAPIService = Depends(get_ml_api_service),
) -> MLSupervisedFeasibilityResponse:
    """Return the shared project-level Phase 8.7 supervised-feasibility assessment.

    This is a project-level, assessment-only endpoint; the recorded readiness status
    is returned verbatim and no area-specific copy is fabricated.
    """
    return service.get_supervised_feasibility()

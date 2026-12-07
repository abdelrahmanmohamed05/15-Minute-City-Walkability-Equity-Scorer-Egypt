"""Liveness and dataset-readiness response shared by root and versioned health routes."""

from fastapi import APIRouter, Depends

from app.core.config import settings
from app.schemas.common import HealthResponse
from app.services.data_loader import DataService, get_data_service

router = APIRouter()


def health_status(service: DataService | None = None) -> HealthResponse:
    """Return API liveness and processed-dataset accessibility without crashing."""
    data_service = service or get_data_service()
    datasets_accessible, active_areas_ready, missing_datasets = (
        data_service.get_health_datasets_status()
    )
    return HealthResponse(
        status="ok",
        service=settings.PROJECT_NAME,
        version=settings.VERSION,
        environment=settings.ENVIRONMENT,
        datasets_accessible=datasets_accessible,
        active_areas_ready=active_areas_ready,
        missing_datasets=missing_datasets,
    )


@router.get("/health", response_model=HealthResponse)
def health(service: DataService = Depends(get_data_service)) -> HealthResponse:
    """Check API liveness and whether processed datasets are accessible."""
    return health_status(service)

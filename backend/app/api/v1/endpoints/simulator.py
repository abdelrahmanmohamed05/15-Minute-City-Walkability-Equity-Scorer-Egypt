"""What-if service simulation endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas.common import ErrorResponse
from app.schemas.simulator import SimulationRequest, SimulationResponse
from app.services.data_loader import DataService, get_data_service
from app.services.simulator_service import Facility, SimulatorService

router = APIRouter(prefix="/areas", tags=["simulator"])

_RESPONSES = {
    404: {"model": ErrorResponse, "description": "Study area not found."},
    409: {"model": ErrorResponse, "description": "Study area is pending boundary acquisition."},
    422: {
        "model": ErrorResponse,
        "description": "Invalid facility, a facility outside the city, or missing data for the area.",
    },
}


@router.post(
    "/{area_id}/simulate",
    response_model=SimulationResponse,
    responses=_RESPONSES,
)
def simulate_facilities(
    area_id: str,
    request: SimulationRequest,
    service: DataService = Depends(get_data_service),
) -> SimulationResponse:
    """Estimate who could reach a hypothetical service on foot, without recomputing walkability."""
    simulator = SimulatorService(service)
    facilities = [
        Facility(category=item.category, lat=item.lat, lon=item.lon)
        for item in request.facilities
    ]
    payload = simulator.simulate(area_id, facilities)
    return SimulationResponse.model_validate(payload)

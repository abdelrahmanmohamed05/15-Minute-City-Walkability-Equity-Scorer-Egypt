"""FastAPI application entrypoint.

Serves the Phase 2-5 processed geospatial walkability, 15-minute network
accessibility, spatial equity, and EPSG:4326 GeoJSON layers for the Egyptian
study areas through the versioned ``/api/v1`` router.
"""

from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.endpoints.health import health_status
from app.api.v1.router import api_router
from app.core.config import settings
from app.schemas.common import ErrorResponse, HealthResponse
from app.services.data_loader import (
    AreaNotFoundError,
    AreaPendingError,
    DataService,
    DatasetMissingError,
    LayerNotFoundError,
    get_data_service,
)
from app.core.logging import setup_logging

setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting %s (%s)", settings.PROJECT_NAME, settings.ENVIRONMENT)
    yield
    logger.info("Stopping %s", settings.PROJECT_NAME)


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=(
        "FastAPI backend serving Phase 2-5 processed geospatial walkability, "
        "15-minute network accessibility, spatial equity, and EPSG:4326 GeoJSON layers "
        "for Egyptian study areas."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _error_response(status_code: int, error_code: str, message: str, detail: str | None = None) -> JSONResponse:
    payload = ErrorResponse(error_code=error_code, message=message, detail=detail)
    return JSONResponse(status_code=status_code, content=payload.model_dump())


@app.exception_handler(AreaNotFoundError)
async def area_not_found_handler(_request: Request, exc: AreaNotFoundError) -> JSONResponse:
    return _error_response(404, "AREA_NOT_FOUND", str(exc))


@app.exception_handler(AreaPendingError)
async def area_pending_handler(_request: Request, exc: AreaPendingError) -> JSONResponse:
    return _error_response(409, "AREA_PENDING", str(exc))


@app.exception_handler(LayerNotFoundError)
async def layer_not_found_handler(_request: Request, exc: LayerNotFoundError) -> JSONResponse:
    return _error_response(404, "LAYER_NOT_FOUND", str(exc))


@app.exception_handler(DatasetMissingError)
async def dataset_missing_handler(_request: Request, exc: DatasetMissingError) -> JSONResponse:
    return _error_response(503, "DATASET_MISSING", str(exc))


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    return _error_response(exc.status_code, "HTTP_ERROR", str(exc.detail))


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return _error_response(
        500,
        "INTERNAL_ERROR",
        "An unexpected internal error occurred while processing the request.",
    )


@app.get("/health", response_model=HealthResponse, tags=["health"])
def root_health(service: DataService = Depends(get_data_service)) -> HealthResponse:
    return health_status(service)


app.include_router(api_router, prefix="/api/v1")

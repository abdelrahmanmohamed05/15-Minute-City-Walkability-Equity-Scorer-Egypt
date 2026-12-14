"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1.endpoints import areas, assistant, health, ml, simulator

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(areas.router)
api_router.include_router(simulator.router)
api_router.include_router(ml.router)
api_router.include_router(assistant.router)

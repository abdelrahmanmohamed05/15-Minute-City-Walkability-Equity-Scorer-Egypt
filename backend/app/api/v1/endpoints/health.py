"""Liveness response shared by the root and versioned health routes."""

from fastapi import APIRouter

from app.core.config import settings

router = APIRouter()


def health_status() -> dict[str, str]:
    return {
        "status": "ok",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT,
    }


@router.get("/health")
def health() -> dict[str, str]:
    return health_status()

"""Central environment configuration for the API."""

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_repo_root() -> Path:
    """Return the repository root that holds the ``data/`` and ``geospatial/`` dirs.

    Resolution order:

    1. An explicit ``REPO_ROOT`` environment variable, when set.
    2. The nearest ancestor directory containing both ``data/`` and
       ``geospatial/`` — the checked-out repository locally, or ``/app`` inside
       the backend container where those directories are read-only mounts.
    3. The legacy ``parents[3]`` layout as a final fallback.
    """
    env_root = os.environ.get("REPO_ROOT")
    if env_root:
        return Path(env_root).resolve()
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "data").is_dir() and (candidate / "geospatial").is_dir():
            return candidate
    return Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Settings loaded from environment variables and an optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PROJECT_NAME: str = "15-Minute City Walkability & Equity Scorer"
    VERSION: str = "0.2.0"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: str = "http://localhost:3000"
    DATA_DIR: Path = _default_repo_root() / "data"
    STUDY_AREAS_CONFIG: Path = _default_repo_root() / "geospatial" / "config" / "study_areas.yaml"
    WALKABILITY_CONFIG: Path = _default_repo_root() / "geospatial" / "config" / "walkability.yaml"
    ACCESSIBILITY_CONFIG: Path = _default_repo_root() / "geospatial" / "config" / "accessibility.yaml"
    EQUITY_CONFIG: Path = _default_repo_root() / "geospatial" / "config" / "equity.yaml"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

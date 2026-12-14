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


def env_file_path() -> Path:
    """Absolute path of the repository-root ``.env`` file.

    The path is resolved from the repository root rather than the current
    working directory, so the API reads the same file whether uvicorn is
    started from the repository root or from ``backend/``. A missing file is
    ignored by ``pydantic-settings``.
    """
    return _default_repo_root() / ".env"


class Settings(BaseSettings):
    """Settings loaded from environment variables and the repository-root .env file."""

    model_config = SettingsConfigDict(
        env_file=str(env_file_path()),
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

    # City assistant: any OpenAI-compatible Chat Completions endpoint. These are
    # optional; empty values keep the assistant switched off and never fail startup.
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = ""
    LLM_API_KEY: str = ""
    LLM_FALLBACK_BASE_URL: str = ""
    LLM_FALLBACK_MODEL: str = ""
    LLM_FALLBACK_API_KEY: str = ""
    LLM_MAX_TOKENS: int = 700
    LLM_TIMEOUT_SECONDS: float = 30.0
    ASSISTANT_ENABLED: bool = True
    ASSISTANT_RATE_LIMIT_PER_MIN: int = 10
    ASSISTANT_RATE_LIMIT_PER_DAY: int = 100
    # Diagnostic switch used by the smoke-test script: "auto" (primary, then the
    # fallback provider), "primary_only" or "fallback_only".
    ASSISTANT_PROVIDER_MODE: str = "auto"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def assistant_available(self) -> bool:
        """True only when the assistant is switched on and a provider key is set."""
        return bool(self.ASSISTANT_ENABLED and self.LLM_API_KEY and self.LLM_BASE_URL and self.LLM_MODEL)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

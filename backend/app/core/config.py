"""Central environment configuration for the API."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_repo_root() -> Path:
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
    DATABASE_URL: str = (
        "postgresql+psycopg://walkability:change_me@localhost:5432/walkability"
    )
    REDIS_URL: str = "redis://localhost:6379/0"
    CORS_ORIGINS: str = "http://localhost:3000"
    DATA_DIR: Path = _default_repo_root() / "data"
    STUDY_AREAS_CONFIG: Path = _default_repo_root() / "geospatial" / "config" / "study_areas.yaml"
    WALKABILITY_CONFIG: Path = _default_repo_root() / "geospatial" / "config" / "walkability.yaml"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

"""Process-wide logging configuration."""

import logging

from app.core.config import settings


def setup_logging() -> None:
    """Configure a single stdout log format for the API process."""
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

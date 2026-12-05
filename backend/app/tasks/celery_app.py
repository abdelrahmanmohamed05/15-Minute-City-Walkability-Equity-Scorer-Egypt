"""Celery application wired to Redis.

No analysis tasks are registered in this skeleton.
"""

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "walkability",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)
celery_app.conf.update(task_track_started=True)

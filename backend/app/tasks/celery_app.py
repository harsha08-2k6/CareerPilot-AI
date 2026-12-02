from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "careerpilot",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "sync-jobs-every-6-hours": {
            "task": "app.tasks.workflows.scheduled_job_sync",
            "schedule": 21600.0,
        },
    },
)

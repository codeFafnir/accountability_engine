from celery import Celery
from celery.schedules import crontab

from app.config import settings

celery_app = Celery("accountability_engine", broker=settings.redis_url, backend=settings.redis_url)
celery_app.set_default()
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone=settings.workspace_tz,
    enable_utc=True,
    beat_schedule={
        "run-daily-followups": {
            "task": "app.workers.tasks.run_daily_followups",
            "schedule": crontab(hour=9, minute=0),
        },
        "sync-all-calendars": {
            "task": "app.workers.tasks.sync_all_calendars",
            "schedule": 6 * 60 * 60,
        },
        "refresh-commitment-statuses": {
            "task": "app.workers.tasks.refresh_commitment_statuses",
            "schedule": 60 * 60,  # every hour
        },
    },
)

celery_app.autodiscover_tasks(["app.workers"])

import app.workers.tasks  # noqa: F401, E402

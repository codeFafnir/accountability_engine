import logging

logger = logging.getLogger(__name__)


def enqueue_post_ingest_tasks(meeting_id: str) -> None:
    try:
        from app.workers.tasks import run_stage2_for_meeting

        run_stage2_for_meeting.delay(meeting_id)
    except Exception as exc:
        logger.warning("Post-ingest background tasks not enqueued: %s", exc)

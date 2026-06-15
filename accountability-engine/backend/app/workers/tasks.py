from datetime import datetime, timezone
import logging
import uuid

from sqlalchemy.orm import Session

from app.db.repositories import commitments as commitments_repo
from app.db.repositories import meetings as meetings_repo
from app.db.repositories import people as people_repo
from app.db.repositories.base import log_audit_event
from app.db.session import SessionLocal
from app.models.entities import CommitmentStatus, FollowUp
from app.services.calendar.context_builder import owner_calendar_context
from app.services.calendar.sync import sync_all_calendars
from app.services.guardrails.discord_gate import can_send_discord_message, should_skip_followup
from app.services.guardrails.escalation import compute_tone_level, compute_status_from_deadline
from app.services.llm import stage2_resolve, stage3_followup, stage4_renegotiate
from app.services.rag import indexer, retriever
from app.services.discord_client import send_channel_follow_up
from app.services.ingest_summary import send_meeting_summary_to_discord
from app.config import settings
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _db_session() -> Session:
    return SessionLocal()


def _alias_for_owner(db: Session, meeting_id: uuid.UUID, owner_id: uuid.UUID):
    segments = meetings_repo.get_segments_for_meeting(db, meeting_id)
    for label in {s.speaker_label for s in segments}:
        alias = people_repo.get_alias_for_label(db, meeting_id, label)
        if alias and alias.person_id == owner_id:
            return alias
        global_alias = people_repo.get_global_alias(db, label)
        if global_alias and global_alias.person_id == owner_id:
            return global_alias
    return None


def _send_followups_for_commitments(db: Session, commitments: list, now: datetime) -> dict:
    items = []
    skipped = 0

    for commitment in commitments:
        if should_skip_followup(commitment.status, commitment.disputed, commitment.informal_filtered):
            logger.info(
                "Follow-up skipped: commitment_id=%s reason=status_or_disputed status=%s",
                commitment.id,
                commitment.status.value,
            )
            skipped += 1
            continue
        owner = commitment.owner
        alias = _alias_for_owner(db, commitment.meeting_id, owner.id) if owner else None
        allowed, reason = can_send_discord_message(owner, alias)
        if not allowed:
            logger.info(
                "Follow-up skipped: commitment_id=%s reason=%s",
                commitment.id,
                reason,
            )
            skipped += 1
            continue

        tone = compute_tone_level(commitment.deadline_at, now)
        if commitments_repo.has_sent_follow_up_at_tone(db, commitment.id, tone, now):
            logger.info(
                "Follow-up skipped: commitment_id=%s reason=already_sent_today tone=%d",
                commitment.id,
                tone,
            )
            skipped += 1
            continue
        citation = commitment.citations[0].excerpt if commitment.citations else ""
        cal_ctx = (
            owner_calendar_context(db, owner.id, commitment.deadline_at, commitment.meeting_id)
            if owner and commitment.deadline_at
            else {"events": []}
        )
        items.append(
            {
                "commitment_id": str(commitment.id),
                "owner_discord_user_id": owner.discord_user_id if owner else None,
                "description": commitment.description,
                "deadline_at": commitment.deadline_at.isoformat() if commitment.deadline_at else None,
                "tone_level": tone,
                "blocked_parties": [],
                "citation_excerpt": citation,
                "owner_calendar_context": cal_ctx,
            }
        )

    if not items:
        logger.info("Follow-up batch empty: skipped_count=%d", skipped)
        return {"sent_count": 0, "skipped_count": skipped}

    logger.info("Follow-up batch: generating messages for %d items", len(items))

    llm_result = stage3_followup.run_stage3_followup(
        {"batch_date": now.date().isoformat(), "items": items}
    )
    sent = 0
    for msg in llm_result["parsed"].get("messages", []):
        commitment = commitments_repo.get_commitment(db, msg["commitment_id"])
        if commitment is None or commitment.owner is None:
            skipped += 1
            continue
        result = send_channel_follow_up(commitment.owner.discord_user_id, msg["body"])
        if not result.ok:
            logger.warning(
                "Follow-up send failed: commitment_id=%s error=%s",
                commitment.id,
                result.error,
            )
            skipped += 1
            continue
        follow_up = commitments_repo.create_follow_up(
            db,
            commitment_id=commitment.id,
            tone_level=msg["tone_level"],
            draft_message=msg["body"],
            scheduled_at=now,
            discord_channel_id=result.channel_id,
        )
        commitments_repo.mark_follow_up_sent(db, follow_up.id, now, result.thread_id)
        logger.info(
            "Follow-up sent: commitment_id=%s message_id=%s thread_id=%s",
            commitment.id,
            result.message_id,
            result.thread_id,
        )
        sent += 1

    logger.info("Follow-up batch complete: sent_count=%d skipped_count=%d", sent, skipped)
    return {"sent_count": sent, "skipped_count": skipped}


@celery_app.task(name="app.workers.tasks.run_daily_followups")
def run_daily_followups() -> dict:
    db = _db_session()
    try:
        now = datetime.now(timezone.utc)
        commitments = commitments_repo.list_commitments_due_for_followup(db, now)
        result = _send_followups_for_commitments(db, commitments, now)
        db.commit()
        return result
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.send_meeting_followups")
def send_meeting_followups(meeting_id: str) -> dict:
    import uuid

    db = _db_session()
    try:
        now = datetime.now(timezone.utc)
        mid = uuid.UUID(meeting_id)
        commitments = commitments_repo.list_commitments_for_meeting(db, mid)
        active_statuses = {
            CommitmentStatus.open,
            CommitmentStatus.on_track,
            CommitmentStatus.approaching,
            CommitmentStatus.due_today,
            CommitmentStatus.overdue,
        }
        active = [
            c
            for c in commitments
            if c.status in active_statuses and not c.disputed and not c.informal_filtered
        ]
        logger.info(
            "Meeting follow-ups starting: meeting_id=%s active_commitments=%d total=%d",
            meeting_id,
            len(active),
            len(commitments),
        )
        result = _send_followups_for_commitments(db, active, now)
        logger.info(
            "Meeting follow-ups complete: meeting_id=%s sent_count=%d skipped_count=%d",
            meeting_id,
            result["sent_count"],
            result["skipped_count"],
        )
        db.commit()
        return {"meeting_id": meeting_id, **result}
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.sync_all_calendars")
def sync_all_calendars_task() -> dict:
    db = _db_session()
    try:
        return sync_all_calendars(db)
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.process_discord_reply")
def process_discord_reply(payload: dict) -> dict:
    db = _db_session()
    try:
        text = (payload.get("text") or "").lower()
        thread_id = payload.get("thread_id")
        follow_ups = db.query(FollowUp).filter_by(discord_thread_id=thread_id).all()
        if not follow_ups:
            return {"action": "ignored"}

        commitment = commitments_repo.get_commitment(db, follow_ups[0].commitment_id)
        if commitment is None:
            return {"action": "ignored"}

        if "didn't agree" in text or "did not agree" in text or "dispute" in text:
            commitments_repo.update_commitment_status(
                db,
                commitment.id,
                status=CommitmentStatus.disputed,
                disputed=True,
            )
            db.commit()
            return {"action": "dispute"}

        rag_context = retriever.build_context_pack(
            use_case="stage4_dispute",
            meeting_id=str(commitment.meeting_id),
            query_text=commitment.description,
            owner_id=str(commitment.owner_id) if commitment.owner_id else None,
        )
        citation = commitment.citations[0] if commitment.citations else None
        llm_result = stage4_renegotiate.run_stage4_renegotiate(
            {
                "commitment": {
                    "id": str(commitment.id),
                    "description": commitment.description,
                    "deadline_at": commitment.deadline_at.isoformat() if commitment.deadline_at else None,
                    "status": commitment.status.value,
                },
                "citation": {
                    "excerpt": citation.excerpt if citation else "",
                    "speaker_label": citation.speaker_label if citation else "",
                },
                "user_reply": payload.get("text", ""),
                "rag_context": rag_context,
                "owner_calendar_context": {"events": []},
                "dependents": [],
            }
        )
        patch = llm_result["parsed"].get("patch", {})
        new_status = patch.get("new_status") or CommitmentStatus.renegotiated.value
        new_deadline = patch.get("new_deadline_at")
        deadline_dt = datetime.fromisoformat(new_deadline) if new_deadline else None
        commitments_repo.update_commitment_status(
            db,
            commitment.id,
            status=CommitmentStatus(new_status),
            deadline_at=deadline_dt,
        )
        commitments_repo.create_renegotiation_event(
            db,
            commitment.id,
            payload.get("text", ""),
            patch,
        )
        log_audit_event(
            db,
            entity_type="commitment",
            entity_id=str(commitment.id),
            event_type="renegotiated",
            payload=patch,
        )
        db.commit()
        return {"action": "renegotiate"}
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.reindex_rag_corpus")
def reindex_rag_corpus(corpus: str = "all") -> dict:
    db = _db_session()
    try:
        return indexer.reindex_corpus(db, corpus)
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.send_ingest_summary")
def send_ingest_summary(meeting_id: str) -> dict:
    db = _db_session()
    try:
        mid = uuid.UUID(meeting_id)
        meeting = meetings_repo.get_meeting(db, mid)
        if meeting is None:
            logger.warning("Ingest summary skipped: meeting not found meeting_id=%s", meeting_id)
            return {"meeting_id": meeting_id, "sent_count": 0, "skipped_count": 0}

        result = send_meeting_summary_to_discord(db, mid)
        if result["sent_count"] > 0:
            now = datetime.now(timezone.utc)
            if meeting.discord_summary_sent_at is None:
                meetings_repo.mark_discord_summary_sent(db, mid, now)
            log_audit_event(
                db,
                entity_type="meeting",
                entity_id=str(mid),
                event_type="discord_summary_sent",
                payload=result,
            )

        db.commit()
        return {"meeting_id": meeting_id, **result}
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.run_stage2_for_meeting")
def run_stage2_for_meeting(meeting_id: str) -> dict:
    db = _db_session()
    try:
        import uuid

        mid = uuid.UUID(meeting_id)
        new_commitments = commitments_repo.list_commitments_for_meeting(db, mid)
        actions_applied = 0
        seen_owners: set[str] = set()

        for commitment in new_commitments:
            if not commitment.owner_id:
                continue
            owner_key = str(commitment.owner_id)
            if owner_key in seen_owners:
                continue
            seen_owners.add(owner_key)

            owner_commits = [c for c in new_commitments if c.owner_id == commitment.owner_id]
            open_existing = commitments_repo.list_open_commitments_for_owner(db, commitment.owner_id)
            result = stage2_resolve.run_stage2_resolve(
                {
                    "new_commitments": [
                        {
                            "id": str(c.id),
                            "owner_id": str(c.owner_id),
                            "description": c.description,
                            "deadline_at": c.deadline_at.isoformat() if c.deadline_at else None,
                        }
                        for c in owner_commits
                    ],
                    "open_commitments": [
                        {
                            "id": str(c.id),
                            "owner_id": str(c.owner_id),
                            "description": c.description,
                            "deadline_at": c.deadline_at.isoformat() if c.deadline_at else None,
                            "status": c.status.value,
                        }
                        for c in open_existing
                    ],
                    "rag_context": retriever.build_context_pack(
                        "stage2_resolve",
                        meeting_id,
                        " ".join(c.description for c in owner_commits),
                        owner_key,
                    ),
                    "owner_calendar_contexts": [],
                }
            )
            actions_applied += len(result["parsed"].get("actions", []))

        db.commit()
        return {"actions_applied": actions_applied}
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.process_discord_mention")
def process_discord_mention(payload: dict) -> dict:
    """Handle @mention: RAG query -> LLM synthesis -> reply tagging asker."""
    from app.services.rag.answer import answer_question
    from app.services.discord_client import post_channel_reply

    try:
        channel_id = payload["channel_id"]
        message_id = payload.get("message_id")
        user_id = payload["user_id"]
        text = payload["text"]

        result = answer_question(text, top_k=settings.discord_rag_top_k)
        send_result = post_channel_reply(
            channel_id=channel_id,
            text=result["answer"],
            reply_to_message_id=message_id,
            mention_user_id=user_id,
        )
        return {
            "ok": send_result.ok,
            "channel_id": channel_id,
            "mock": send_result.mock,
            "sources_used": result.get("sources_used", 0),
        }
    except Exception as exc:  # noqa: BLE001
        logger.error("process_discord_mention failed: %s", exc)
        return {"ok": False, "channel_id": payload.get("channel_id"), "error": str(exc)}


# Statuses that should never be touched by the automatic refresh.
_TERMINAL_STATUSES = {
    CommitmentStatus.completed,
    CommitmentStatus.withdrawn,
    CommitmentStatus.disputed,
    CommitmentStatus.renegotiated,
    CommitmentStatus.pending_identity,
}


@celery_app.task(name="app.workers.tasks.refresh_commitment_statuses")
def refresh_commitment_statuses() -> dict:
    """Recompute status and escalation_level for every active commitment.

    Runs hourly so that urgency ages naturally — open/on_track/approaching/due_today/overdue
    are updated relative to the current time without waiting for a user action.
    Terminal or manually-set statuses (completed, withdrawn, disputed, renegotiated,
    pending_identity) are never overwritten.
    """
    db = _db_session()
    try:
        now = datetime.now(timezone.utc)
        active = commitments_repo.list_active_commitments(db)
        updated = 0
        skipped = 0

        for commitment in active:
            if commitment.status in _TERMINAL_STATUSES or commitment.disputed:
                skipped += 1
                continue

            new_status, new_escalation = compute_status_from_deadline(commitment.deadline_at, now)

            if new_status == commitment.status and new_escalation == commitment.escalation_level:
                continue

            old_status = commitment.status
            commitment.status = new_status
            commitment.escalation_level = new_escalation

            if old_status != new_status:
                commitments_repo.create_status_update(
                    db,
                    commitment_id=commitment.id,
                    previous_status=old_status,
                    new_status=new_status,
                    note="auto-aged by refresh_commitment_statuses",
                )

            updated += 1

        db.commit()
        logger.info(
            "refresh_commitment_statuses: updated=%d skipped=%d total=%d",
            updated,
            skipped,
            len(active),
        )
        return {"updated": updated, "skipped": skipped, "total": len(active)}
    finally:
        db.close()

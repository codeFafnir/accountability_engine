import logging
import uuid
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.db.repositories import commitments as commitments_repo
from app.db.repositories import discord_sends as discord_sends_repo
from app.db.repositories import meetings as meetings_repo
from app.models.entities import Commitment, Meeting
from app.services.commitment_graph import dedupe_commitments
from app.services.discord_client import send_channel_follow_up
from app.services.guardrails.escalation import compute_tone_level

logger = logging.getLogger(__name__)

SEVERITY_LABELS: dict[int, str] = {
    1: "Low",
    2: "Medium",
    3: "High",
    4: "Critical",
}


def severity_label(tone_level: int) -> str:
    return SEVERITY_LABELS.get(tone_level, "Low")


def format_due_date(deadline_at: datetime | None) -> str:
    if deadline_at is None:
        return "No deadline"
    return deadline_at.strftime("%b %d, %Y")


def format_person_summary(
    meeting: Meeting,
    commitments: list[Commitment],
    now: datetime,
) -> str:
    date_str = (
        meeting.occurred_at.strftime("%b %d, %Y")
        if meeting.occurred_at
        else "date unknown"
    )
    meeting_url = f"{settings.frontend_url.rstrip('/')}/meetings/{meeting.id}"
    lines = [
        f"Here are your commitments from **{meeting.title}** ({date_str}):",
        f"🔗 View meeting: {meeting_url}",
        "",
    ]
    sorted_commitments = sorted(
        commitments,
        key=lambda commitment: (
            commitment.deadline_at is None,
            commitment.deadline_at or datetime.max.replace(tzinfo=timezone.utc),
        ),
    )
    for index, commitment in enumerate(sorted_commitments, start=1):
        tone = compute_tone_level(commitment.deadline_at, now)
        lines.append(
            f"{index}. [{meeting.title}] {commitment.description} — Due: {format_due_date(commitment.deadline_at)} — Severity: {severity_label(tone)}"
        )
    task_word = "task" if len(commitments) == 1 else "tasks"
    lines.extend(["", f"Total: {len(commitments)} {task_word}"])
    return "\n".join(lines)


def group_commitments_by_owner(
    commitments: list[Commitment],
) -> dict[uuid.UUID, list[Commitment]]:
    deduped = dedupe_commitments(commitments)
    grouped: dict[uuid.UUID, list[Commitment]] = defaultdict(list)
    for commitment in deduped:
        if commitment.owner_id is not None:
            grouped[commitment.owner_id].append(commitment)
    return grouped


def send_meeting_summary_to_discord(db: Session, meeting_id: uuid.UUID) -> dict:
    meeting = meetings_repo.get_meeting(db, meeting_id)
    if meeting is None:
        logger.warning("Discord summary skipped: meeting not found meeting_id=%s", meeting_id)
        return {"sent_count": 0, "skipped_count": 0, "channel_results": []}

    now = datetime.now(timezone.utc)
    commitments = commitments_repo.list_commitments_for_meeting(db, meeting_id)
    grouped = group_commitments_by_owner(commitments)
    target_channel = settings.discord_commitments_channel_id or "mock-commitments"

    logger.info(
        "Discord summary send starting: meeting_id=%s title=%s owners=%d commitments=%d target_channel=%s",
        meeting_id,
        meeting.title,
        len(grouped),
        len(commitments),
        target_channel,
    )

    sent = 0
    skipped = 0
    channel_results: list[dict] = []

    for owner_id, owner_commitments in grouped.items():
        owner = owner_commitments[0].owner
        result_entry = {
            "owner_id": str(owner_id),
            "owner_name": owner.display_name if owner else None,
            "channel_id": target_channel,
            "status": "skipped",
            "reason": None,
            "message_id": None,
        }

        if owner is None or not owner.discord_user_id:
            logger.info(
                "Discord summary skipped owner: meeting_id=%s owner_id=%s reason=no_discord_user_id",
                meeting_id,
                owner_id,
            )
            result_entry["reason"] = "no_discord_user_id"
            channel_results.append(result_entry)
            skipped += 1
            continue

        existing = discord_sends_repo.get_existing_send(
            db, meeting_id, target_channel, owner_id
        )
        if existing is not None:
            logger.info(
                "Discord summary dedup skip: meeting_id=%s owner_id=%s channel=%s existing_message_id=%s",
                meeting_id,
                owner_id,
                target_channel,
                existing.discord_message_id,
            )
            result_entry["reason"] = "already_sent_to_channel"
            result_entry["message_id"] = existing.discord_message_id
            channel_results.append(result_entry)
            skipped += 1
            continue

        message = format_person_summary(meeting, owner_commitments, now)
        logger.info(
            "Discord summary sending: meeting_id=%s owner=%s discord_user_id=%s commitments=%d",
            meeting_id,
            owner.display_name,
            owner.discord_user_id,
            len(owner_commitments),
        )
        send_result = send_channel_follow_up(owner.discord_user_id, message)
        if not send_result.ok:
            logger.warning(
                "Discord summary failed: meeting_id=%s owner=%s error=%s",
                meeting_id,
                owner.display_name,
                send_result.error,
            )
            result_entry["reason"] = f"discord_error: {send_result.error}"
            channel_results.append(result_entry)
            skipped += 1
            continue

        discord_sends_repo.record_send(
            db,
            meeting_id=meeting_id,
            channel_id=target_channel,
            owner_id=owner_id,
            discord_message_id=send_result.message_id,
            discord_thread_id=send_result.thread_id,
            mock=send_result.mock,
            sent_at=now,
        )
        logger.info(
            "Discord summary sent: meeting_id=%s owner=%s message_id=%s mock=%s",
            meeting_id,
            owner.display_name,
            send_result.message_id,
            send_result.mock,
        )
        result_entry.update(
            status="sent", reason=None, message_id=send_result.message_id
        )
        channel_results.append(result_entry)
        sent += 1

    logger.info(
        "Discord summary complete: meeting_id=%s sent_count=%d skipped_count=%d",
        meeting_id,
        sent,
        skipped,
    )
    return {
        "sent_count": sent,
        "skipped_count": skipped,
        "channel_results": channel_results,
    }

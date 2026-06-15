from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.entities import CommitmentStatus


def compute_tone_level(deadline_at: datetime | None, as_of: datetime | None = None) -> int:
    if deadline_at is None:
        return 1
    now = as_of or datetime.now(timezone.utc)
    deadline = deadline_at if deadline_at.tzinfo else deadline_at.replace(tzinfo=timezone.utc)
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    delta_days = (now.date() - deadline.date()).days
    if delta_days <= -1:
        return 1
    if delta_days == 0:
        return 2
    if delta_days <= 2:
        return 3
    if delta_days >= 5:
        return 4
    return 3


def compute_escalation_level(tone_level: int) -> int:
    return tone_level


def compute_status_from_deadline(
    deadline_at: datetime | None,
    as_of: datetime | None = None,
) -> tuple["CommitmentStatus", int]:
    """Return (CommitmentStatus, escalation_level) based on how close the deadline is to now.

    Designed to be called periodically so stored status ages over time.
    Returns (open, 1) when there is no deadline.
    """
    from app.models.entities import CommitmentStatus

    tone = compute_tone_level(deadline_at, as_of)

    if deadline_at is None:
        return CommitmentStatus.open, 1

    now = as_of or datetime.now(timezone.utc)
    deadline = deadline_at if deadline_at.tzinfo else deadline_at.replace(tzinfo=timezone.utc)
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    delta_days = (now.date() - deadline.date()).days

    if delta_days <= -3:
        status = CommitmentStatus.on_track
    elif delta_days <= -1:
        status = CommitmentStatus.approaching
    elif delta_days == 0:
        status = CommitmentStatus.due_today
    else:
        status = CommitmentStatus.overdue

    return status, tone

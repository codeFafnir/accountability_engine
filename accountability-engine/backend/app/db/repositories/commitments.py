import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import (
    AuditEvent,
    Commitment,
    CommitmentCoOwner,
    CommitmentDependency,
    CommitmentStatus,
    FollowUp,
    FollowUpState,
    RenegotiationEvent,
    StatusUpdate,
    TranscriptCitation,
)


def create_commitment(
    db: Session,
    meeting_id: uuid.UUID,
    description: str,
    owner_id: uuid.UUID | None,
    deadline_at: datetime | None,
    status: CommitmentStatus,
    escalation_level: int,
    informal_filtered: bool,
    extraction_confidence: float | None,
    gemini_request_id: str | None,
    gemini_model: str | None,
) -> Commitment:
    commitment = Commitment(
        meeting_id=meeting_id,
        owner_id=owner_id,
        description=description,
        deadline_at=deadline_at,
        status=status,
        escalation_level=escalation_level,
        informal_filtered=informal_filtered,
        extraction_confidence=extraction_confidence,
        gemini_request_id=gemini_request_id,
        gemini_model=gemini_model,
    )
    db.add(commitment)
    db.flush()
    return commitment


def get_commitment(db: Session, commitment_id: uuid.UUID) -> Commitment | None:
    stmt = (
        select(Commitment)
        .options(
            joinedload(Commitment.citations),
            joinedload(Commitment.dependencies),
            joinedload(Commitment.follow_ups),
            joinedload(Commitment.owner),
        )
        .where(Commitment.id == commitment_id)
    )
    return db.scalar(stmt)


def list_commitments(db: Session) -> list[Commitment]:
    stmt = select(Commitment).options(
        joinedload(Commitment.owner),
        joinedload(Commitment.citations),
        joinedload(Commitment.dependencies),
        joinedload(Commitment.co_owners),
    )
    return list(db.scalars(stmt).unique())


def list_commitments_for_meeting(db: Session, meeting_id: uuid.UUID) -> list[Commitment]:
    stmt = (
        select(Commitment)
        .options(
            joinedload(Commitment.owner),
            joinedload(Commitment.citations),
        )
        .where(Commitment.meeting_id == meeting_id)
    )
    return list(db.scalars(stmt).unique())


def list_open_commitments_for_owner(db: Session, owner_id: uuid.UUID) -> list[Commitment]:
    open_statuses = [
        CommitmentStatus.open,
        CommitmentStatus.on_track,
        CommitmentStatus.approaching,
        CommitmentStatus.due_today,
        CommitmentStatus.overdue,
        CommitmentStatus.pending_identity,
    ]
    stmt = select(Commitment).where(
        Commitment.owner_id == owner_id,
        Commitment.status.in_(open_statuses),
    )
    return list(db.scalars(stmt))


def list_active_commitments(db: Session) -> list[Commitment]:
    """Return all commitments whose status should be aged by the hourly refresh task."""
    active_statuses = [
        CommitmentStatus.open,
        CommitmentStatus.on_track,
        CommitmentStatus.approaching,
        CommitmentStatus.due_today,
        CommitmentStatus.overdue,
    ]
    stmt = (
        select(Commitment)
        .where(
            Commitment.status.in_(active_statuses),
            Commitment.disputed.is_(False),
            Commitment.informal_filtered.is_(False),
        )
    )
    return list(db.scalars(stmt))


def list_commitments_due_for_followup(db: Session, as_of: datetime) -> list[Commitment]:
    active_statuses = [
        CommitmentStatus.open,
        CommitmentStatus.on_track,
        CommitmentStatus.approaching,
        CommitmentStatus.due_today,
        CommitmentStatus.overdue,
    ]
    stmt = (
        select(Commitment)
        .options(joinedload(Commitment.owner), joinedload(Commitment.dependencies))
        .where(
            Commitment.status.in_(active_statuses),
            Commitment.disputed.is_(False),
            Commitment.informal_filtered.is_(False),
        )
    )
    return list(db.scalars(stmt).unique())


def update_commitment_fields(
    db: Session,
    commitment_id: uuid.UUID,
    description: str | None = None,
    deadline_at: datetime | None = None,
) -> Commitment | None:
    commitment = db.get(Commitment, commitment_id)
    if commitment is None:
        return None
    if description is not None:
        commitment.description = description
    if deadline_at is not None:
        commitment.deadline_at = deadline_at
    db.flush()
    return commitment


def update_commitment_status(
    db: Session,
    commitment_id: uuid.UUID,
    status: CommitmentStatus,
    disputed: bool | None = None,
    deadline_at: datetime | None = None,
) -> Commitment | None:
    commitment = db.get(Commitment, commitment_id)
    if commitment is None:
        return None
    commitment.status = status
    if disputed is not None:
        commitment.disputed = disputed
    if deadline_at is not None:
        commitment.deadline_at = deadline_at
    db.flush()
    return commitment


def create_citation(
    db: Session,
    commitment_id: uuid.UUID,
    segment_id: uuid.UUID | None,
    excerpt: str,
    speaker_label: str,
) -> TranscriptCitation:
    citation = TranscriptCitation(
        commitment_id=commitment_id,
        segment_id=segment_id,
        excerpt=excerpt,
        speaker_label=speaker_label,
    )
    db.add(citation)
    db.flush()
    return citation


def create_dependency(
    db: Session,
    commitment_id: uuid.UUID,
    blocked_person_id: uuid.UUID,
) -> CommitmentDependency:
    dep = CommitmentDependency(
        commitment_id=commitment_id,
        blocked_person_id=blocked_person_id,
    )
    db.add(dep)
    db.flush()
    return dep


def create_follow_up(
    db: Session,
    commitment_id: uuid.UUID,
    tone_level: int,
    draft_message: str,
    scheduled_at: datetime,
    discord_channel_id: str | None = None,
) -> FollowUp:
    follow_up = FollowUp(
        commitment_id=commitment_id,
        tone_level=tone_level,
        draft_message=draft_message,
        scheduled_at=scheduled_at,
        discord_channel_id=discord_channel_id,
        state=FollowUpState.scheduled,
    )
    db.add(follow_up)
    db.flush()
    return follow_up


def mark_follow_up_sent(
    db: Session,
    follow_up_id: uuid.UUID,
    sent_at: datetime,
    discord_thread_id: str | None,
) -> FollowUp | None:
    follow_up = db.get(FollowUp, follow_up_id)
    if follow_up is None:
        return None
    follow_up.sent_at = sent_at
    follow_up.state = FollowUpState.sent
    follow_up.discord_thread_id = discord_thread_id
    db.flush()
    return follow_up


def has_sent_follow_up_at_tone(
    db: Session,
    commitment_id: uuid.UUID,
    tone_level: int,
    on_date: datetime,
) -> bool:
    day_start = on_date.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start.replace(hour=23, minute=59, second=59, microsecond=999999)
    stmt = select(FollowUp).where(
        FollowUp.commitment_id == commitment_id,
        FollowUp.tone_level == tone_level,
        FollowUp.state == FollowUpState.sent,
        FollowUp.sent_at >= day_start,
        FollowUp.sent_at <= day_end,
    )
    return db.scalar(stmt) is not None


def create_renegotiation_event(
    db: Session,
    commitment_id: uuid.UUID,
    user_reply: str,
    llm_patch: dict | None,
) -> RenegotiationEvent:
    event = RenegotiationEvent(
        commitment_id=commitment_id,
        user_reply=user_reply,
        llm_patch=llm_patch,
    )
    db.add(event)
    db.flush()
    return event


def list_audit_events_for_entity(
    db: Session,
    entity_type: str,
    entity_id: str,
) -> list[AuditEvent]:
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.entity_type == entity_type, AuditEvent.entity_id == entity_id)
        .order_by(AuditEvent.created_at)
    )
    return list(db.scalars(stmt))


def add_co_owner(
    db: Session,
    commitment_id: uuid.UUID,
    person_id: uuid.UUID,
) -> CommitmentCoOwner | None:
    stmt = select(CommitmentCoOwner).where(
        CommitmentCoOwner.commitment_id == commitment_id,
        CommitmentCoOwner.person_id == person_id,
    )
    existing = db.scalar(stmt)
    if existing is not None:
        return existing
    co_owner = CommitmentCoOwner(commitment_id=commitment_id, person_id=person_id)
    db.add(co_owner)
    db.flush()
    return co_owner


def list_co_owners(db: Session, commitment_id: uuid.UUID) -> list[CommitmentCoOwner]:
    stmt = select(CommitmentCoOwner).where(CommitmentCoOwner.commitment_id == commitment_id)
    return list(db.scalars(stmt))


def create_status_update(
    db: Session,
    commitment_id: uuid.UUID,
    previous_status: CommitmentStatus,
    new_status: CommitmentStatus,
    note: str | None,
) -> StatusUpdate:
    update = StatusUpdate(
        commitment_id=commitment_id,
        previous_status=previous_status,
        new_status=new_status,
        note=note,
    )
    db.add(update)
    db.flush()
    return update


def list_status_updates(db: Session, commitment_id: uuid.UUID) -> list[StatusUpdate]:
    stmt = (
        select(StatusUpdate)
        .where(StatusUpdate.commitment_id == commitment_id)
        .order_by(StatusUpdate.created_at)
    )
    return list(db.scalars(stmt))

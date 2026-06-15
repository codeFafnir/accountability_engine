import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import (
    AuditEvent,
    Commitment,
    CommitmentDependency,
    DiscordMessage,
    FollowUp,
    Meeting,
    MeetingChannelSend,
    RenegotiationEvent,
    SpeakerAlias,
    StatusUpdate,
    TranscriptCitation,
    TranscriptSegment,
)


def create_meeting(
    db: Session,
    title: str,
    occurred_at: datetime | None,
    source_type: str,
    raw_vtt_path: str | None,
    calendar_event_id: uuid.UUID | None = None,
) -> Meeting:
    meeting = Meeting(
        title=title,
        occurred_at=occurred_at,
        source_type=source_type,
        raw_vtt_path=raw_vtt_path,
        calendar_event_id=calendar_event_id,
    )
    db.add(meeting)
    db.flush()
    return meeting


def get_meeting(db: Session, meeting_id: uuid.UUID) -> Meeting | None:
    return db.get(Meeting, meeting_id)


def list_meetings(db: Session) -> list[Meeting]:
    return list(db.scalars(select(Meeting).order_by(Meeting.created_at.desc())))


def update_meeting_calendar_link(
    db: Session,
    meeting_id: uuid.UUID,
    calendar_event_id: uuid.UUID,
) -> Meeting | None:
    meeting = get_meeting(db, meeting_id)
    if meeting is None:
        return None
    meeting.calendar_event_id = calendar_event_id
    db.flush()
    return meeting


def mark_discord_summary_sent(
    db: Session,
    meeting_id: uuid.UUID,
    sent_at: datetime,
) -> Meeting | None:
    meeting = get_meeting(db, meeting_id)
    if meeting is None:
        return None
    meeting.discord_summary_sent_at = sent_at
    db.flush()
    return meeting


def create_segments(
    db: Session,
    meeting_id: uuid.UUID,
    segments: list[dict],
) -> list[TranscriptSegment]:
    rows: list[TranscriptSegment] = []
    for seg in segments:
        row = TranscriptSegment(
            meeting_id=meeting_id,
            speaker_label=seg["speaker_label"],
            text=seg["text"],
            start_ms=seg["start_ms"],
            end_ms=seg["end_ms"],
            segment_index=seg["segment_index"],
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return rows


def get_segments_for_meeting(db: Session, meeting_id: uuid.UUID) -> list[TranscriptSegment]:
    stmt = (
        select(TranscriptSegment)
        .where(TranscriptSegment.meeting_id == meeting_id)
        .order_by(TranscriptSegment.segment_index)
    )
    return list(db.scalars(stmt))


def get_segment_by_index(
    db: Session,
    meeting_id: uuid.UUID,
    segment_index: int,
) -> TranscriptSegment | None:
    stmt = select(TranscriptSegment).where(
        TranscriptSegment.meeting_id == meeting_id,
        TranscriptSegment.segment_index == segment_index,
    )
    return db.scalar(stmt)


def list_all_segments(db: Session) -> list[TranscriptSegment]:
    return list(db.scalars(select(TranscriptSegment).order_by(TranscriptSegment.segment_index)))


def delete_meeting(db: Session, meeting_id: uuid.UUID) -> bool:
    meeting = get_meeting(db, meeting_id)
    if meeting is None:
        return False

    commitment_ids = list(
        db.scalars(select(Commitment.id).where(Commitment.meeting_id == meeting_id))
    )
    commitment_id_strs = [str(cid) for cid in commitment_ids]

    if commitment_ids:
        follow_up_ids = list(
            db.scalars(
                select(FollowUp.id).where(FollowUp.commitment_id.in_(commitment_ids))
            )
        )
        if follow_up_ids:
            db.execute(delete(DiscordMessage).where(DiscordMessage.follow_up_id.in_(follow_up_ids)))
        db.execute(delete(FollowUp).where(FollowUp.commitment_id.in_(commitment_ids)))
        db.execute(delete(RenegotiationEvent).where(RenegotiationEvent.commitment_id.in_(commitment_ids)))
        db.execute(delete(StatusUpdate).where(StatusUpdate.commitment_id.in_(commitment_ids)))
        db.execute(delete(CommitmentDependency).where(CommitmentDependency.commitment_id.in_(commitment_ids)))
        db.execute(delete(TranscriptCitation).where(TranscriptCitation.commitment_id.in_(commitment_ids)))
        db.execute(delete(Commitment).where(Commitment.meeting_id == meeting_id))

    db.execute(delete(MeetingChannelSend).where(MeetingChannelSend.meeting_id == meeting_id))
    db.execute(delete(TranscriptSegment).where(TranscriptSegment.meeting_id == meeting_id))
    db.execute(delete(SpeakerAlias).where(SpeakerAlias.meeting_id == meeting_id))
    db.execute(
        delete(AuditEvent).where(
            AuditEvent.entity_type == "meeting",
            AuditEvent.entity_id == str(meeting_id),
        )
    )
    if commitment_id_strs:
        db.execute(
            delete(AuditEvent).where(
                AuditEvent.entity_type == "commitment",
                AuditEvent.entity_id.in_(commitment_id_strs),
            )
        )

    if meeting.raw_vtt_path:
        vtt_path = Path(meeting.raw_vtt_path)
        if vtt_path.is_file():
            vtt_path.unlink()

    db.delete(meeting)
    db.flush()
    return True

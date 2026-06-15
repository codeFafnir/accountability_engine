import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import MeetingChannelSend


def get_existing_send(
    db: Session,
    meeting_id: uuid.UUID,
    channel_id: str,
    owner_id: uuid.UUID | None,
) -> MeetingChannelSend | None:
    stmt = select(MeetingChannelSend).where(
        MeetingChannelSend.meeting_id == meeting_id,
        MeetingChannelSend.channel_id == channel_id,
        MeetingChannelSend.owner_id == owner_id,
    )
    return db.scalar(stmt)


def record_send(
    db: Session,
    *,
    meeting_id: uuid.UUID,
    channel_id: str,
    owner_id: uuid.UUID | None,
    discord_message_id: str | None,
    discord_thread_id: str | None,
    mock: bool,
    sent_at: datetime,
) -> MeetingChannelSend:
    row = MeetingChannelSend(
        meeting_id=meeting_id,
        channel_id=channel_id,
        owner_id=owner_id,
        discord_message_id=discord_message_id,
        discord_thread_id=discord_thread_id,
        mock=mock,
        sent_at=sent_at,
    )
    db.add(row)
    db.flush()
    return row


def list_sends_for_meeting(
    db: Session, meeting_id: uuid.UUID
) -> list[MeetingChannelSend]:
    stmt = select(MeetingChannelSend).where(
        MeetingChannelSend.meeting_id == meeting_id
    )
    return list(db.scalars(stmt))

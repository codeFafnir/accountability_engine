import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class CommitmentStatus(str, enum.Enum):
    pending_identity = "pending_identity"
    open = "open"
    on_track = "on_track"
    approaching = "approaching"
    due_today = "due_today"
    overdue = "overdue"
    completed = "completed"
    renegotiated = "renegotiated"
    disputed = "disputed"
    withdrawn = "withdrawn"


class ResolutionStatus(str, enum.Enum):
    auto = "auto"
    confirmed = "confirmed"
    ambiguous = "ambiguous"
    unresolved = "unresolved"
    blocked = "blocked"


class FollowUpState(str, enum.Enum):
    scheduled = "scheduled"
    sent = "sent"
    cancelled = "cancelled"


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(512), default="Untitled meeting")
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_type: Mapped[str] = mapped_column(String(64), default="zoom_vtt")
    calendar_event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("calendar_events.id"), nullable=True)
    raw_vtt_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    discord_summary_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    segments: Mapped[list["TranscriptSegment"]] = relationship(back_populates="meeting")
    commitments: Mapped[list["Commitment"]] = relationship(back_populates="meeting")


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("meetings.id"), index=True)
    speaker_label: Mapped[str] = mapped_column(String(256))
    speaker_alias_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("speaker_aliases.id"), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    start_ms: Mapped[int] = mapped_column(Integer, default=0)
    end_ms: Mapped[int] = mapped_column(Integer, default=0)
    segment_index: Mapped[int] = mapped_column(Integer)

    meeting: Mapped["Meeting"] = relationship(back_populates="segments")


class Person(Base):
    __tablename__ = "people"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    display_name: Mapped[str] = mapped_column(String(256))
    email: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    discord_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    google_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript_aliases: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SpeakerAlias(Base):
    __tablename__ = "speaker_aliases"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    transcript_label: Mapped[str] = mapped_column(String(256), index=True)
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("people.id"), nullable=True)
    resolution_status: Mapped[ResolutionStatus] = mapped_column(Enum(ResolutionStatus), default=ResolutionStatus.unresolved)
    resolution_source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    match_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    evidence: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("meetings.id"), nullable=True)


class CalendarEvent(Base):
    __tablename__ = "calendar_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[str] = mapped_column(String(256), unique=True)
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("people.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(512))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attendee_emails: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    is_all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Commitment(Base):
    __tablename__ = "commitments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("meetings.id"), index=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("people.id"), nullable=True)
    description: Mapped[str] = mapped_column(Text)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[CommitmentStatus] = mapped_column(Enum(CommitmentStatus), default=CommitmentStatus.open)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    disputed: Mapped[bool] = mapped_column(Boolean, default=False)
    informal_filtered: Mapped[bool] = mapped_column(Boolean, default=False)
    extraction_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    gemini_request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    gemini_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    meeting: Mapped["Meeting"] = relationship(back_populates="commitments")
    owner: Mapped["Person | None"] = relationship()
    citations: Mapped[list["TranscriptCitation"]] = relationship(back_populates="commitment")
    dependencies: Mapped[list["CommitmentDependency"]] = relationship(back_populates="commitment")
    co_owners: Mapped[list["CommitmentCoOwner"]] = relationship(back_populates="commitment")
    follow_ups: Mapped[list["FollowUp"]] = relationship(back_populates="commitment")
    status_updates: Mapped[list["StatusUpdate"]] = relationship(back_populates="commitment")


class StatusUpdate(Base):
    __tablename__ = "status_updates"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("commitments.id"), index=True)
    previous_status: Mapped[CommitmentStatus] = mapped_column(Enum(CommitmentStatus))
    new_status: Mapped[CommitmentStatus] = mapped_column(Enum(CommitmentStatus))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    commitment: Mapped["Commitment"] = relationship(back_populates="status_updates")


class CommitmentDependency(Base):
    __tablename__ = "commitment_dependencies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("commitments.id"), index=True)
    blocked_person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("people.id"))

    commitment: Mapped["Commitment"] = relationship(back_populates="dependencies")


class CommitmentCoOwner(Base):
    __tablename__ = "commitment_co_owners"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("commitments.id"), index=True)
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("people.id"))

    commitment: Mapped["Commitment"] = relationship(back_populates="co_owners")
    person: Mapped["Person"] = relationship()

    __table_args__ = (UniqueConstraint("commitment_id", "person_id", name="uq_co_owner"),)


class TranscriptCitation(Base):
    __tablename__ = "transcript_citations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("commitments.id"), index=True)
    segment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("transcript_segments.id"), nullable=True)
    excerpt: Mapped[str] = mapped_column(Text)
    speaker_label: Mapped[str] = mapped_column(String(256))

    commitment: Mapped["Commitment"] = relationship(back_populates="citations")


class FollowUp(Base):
    __tablename__ = "follow_ups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("commitments.id"), index=True)
    tone_level: Mapped[int] = mapped_column(Integer)
    draft_message: Mapped[str] = mapped_column(Text)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    state: Mapped[FollowUpState] = mapped_column(Enum(FollowUpState), default=FollowUpState.scheduled)
    discord_channel_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discord_thread_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    commitment: Mapped["Commitment"] = relationship(back_populates="follow_ups")
    discord_messages: Mapped[list["DiscordMessage"]] = relationship(back_populates="follow_up")


class DiscordMessage(Base):
    __tablename__ = "discord_messages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    follow_up_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("follow_ups.id"), nullable=True)
    discord_message_id: Mapped[str] = mapped_column(String(64))
    channel_id: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    follow_up: Mapped["FollowUp | None"] = relationship(back_populates="discord_messages")


class MeetingChannelSend(Base):
    __tablename__ = "meeting_channel_sends"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    meeting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meetings.id", ondelete="CASCADE"),
        index=True,
    )
    channel_id: Mapped[str] = mapped_column(String(64))
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id"), nullable=True
    )
    discord_message_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    discord_thread_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mock: Mapped[bool] = mapped_column(Boolean, default=False)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "meeting_id", "channel_id", "owner_id", name="uq_meeting_channel_owner"
        ),
    )


class RenegotiationEvent(Base):
    __tablename__ = "renegotiation_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("commitments.id"), index=True)
    user_reply: Mapped[str] = mapped_column(Text)
    llm_patch: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[str] = mapped_column(String(64))
    event_type: Mapped[str] = mapped_column(String(128))
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RagIndexState(Base):
    __tablename__ = "rag_index_state"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    corpus: Mapped[str] = mapped_column(String(64), unique=True)
    index_path: Mapped[str] = mapped_column(String(1024))
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    last_built_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    backend: Mapped[str] = mapped_column(String(32), default="hnsw")

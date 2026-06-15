from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.entities import CommitmentStatus, FollowUpState, ResolutionStatus


class MeetingCreate(BaseModel):
    title: str = "Untitled meeting"
    occurred_at: datetime | None = None


class SegmentOut(BaseModel):
    speaker_label: str
    text: str
    start_ms: int
    end_ms: int
    segment_index: int

    model_config = {"from_attributes": True}


class MeetingOut(BaseModel):
    id: UUID
    title: str
    occurred_at: datetime | None
    calendar_event_id: UUID | None
    source_type: str
    discord_summary_sent_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class MeetingListItem(BaseModel):
    id: UUID
    title: str
    occurred_at: datetime | None
    source_type: str
    commitment_count: int
    discord_summary_sent_at: datetime | None = None
    created_at: datetime


class MeetingsListOut(BaseModel):
    meetings: list[MeetingListItem]


class CommitmentSummary(BaseModel):
    id: UUID
    description: str
    deadline_at: datetime | None
    status: CommitmentStatus
    owner: str | None = None
    meeting_id: UUID | None = None
    meeting_title: str | None = None

    model_config = {"from_attributes": True}


class SpeakerSummary(BaseModel):
    label: str
    resolution_status: ResolutionStatus
    person_id: UUID | None


class MeetingDetailOut(BaseModel):
    meeting: MeetingOut
    segments: list[SegmentOut]
    commitments: list[CommitmentSummary]
    speakers: list[SpeakerSummary]


class IngestOut(BaseModel):
    meeting_id: UUID
    segment_count: int
    speaker_labels: list[str]
    unresolved_speakers: list[dict[str, str]]
    commitment_count: int
    pending_identity_count: int


class ChannelSendResult(BaseModel):
    owner_id: str | None
    owner_name: str | None
    channel_id: str
    status: str
    reason: str | None
    message_id: str | None


class SendCommitmentsOut(BaseModel):
    meeting_id: UUID
    sent_count: int
    skipped_count: int
    sent_at: datetime
    channel_results: list[ChannelSendResult] = Field(default_factory=list)


class SpeakerCandidate(BaseModel):
    person_id: UUID
    display_name: str
    email: str | None
    score: float


class SpeakerStatusOut(BaseModel):
    transcript_label: str
    resolution_status: ResolutionStatus
    person_id: UUID | None
    match_confidence: float
    candidates: list[SpeakerCandidate] = Field(default_factory=list)


class SpeakersListOut(BaseModel):
    speakers: list[SpeakerStatusOut]


class SpeakerConfirmIn(BaseModel):
    transcript_label: str
    person_id: UUID


class SpeakerConfirmOut(BaseModel):
    transcript_label: str
    person_id: UUID
    resolution_status: ResolutionStatus


class GraphNodeType(str, Enum):
    commitment = "commitment"
    person = "person"


class GraphEdgeType(str, Enum):
    owns = "owns"
    blocked_by = "blocked_by"


class GraphNode(BaseModel):
    id: str
    type: GraphNodeType
    label: str
    status: str | None = None
    deadline_at: datetime | None = None
    speaker_label: str | None = None
    meeting_id: str | None = None
    meeting_title: str | None = None


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    type: GraphEdgeType


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class CitationOut(BaseModel):
    excerpt: str
    speaker_label: str
    segment_index: int | None = None


class ExtractionOut(BaseModel):
    confidence: float | None
    gemini_request_id: str | None
    model: str | None


class CalendarEventOut(BaseModel):
    title: str
    starts_at: datetime
    ends_at: datetime
    is_all_day: bool


class CalendarContextOut(BaseModel):
    events: list[CalendarEventOut] = Field(default_factory=list)
    open_commitment_count_that_week: int = 0


class FollowUpOut(BaseModel):
    tone_level: int
    draft_message: str
    sent_at: datetime | None
    discord_replies: list[str] = Field(default_factory=list)


class StatusUpdateOut(BaseModel):
    previous_status: CommitmentStatus
    new_status: CommitmentStatus
    note: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditEventOut(BaseModel):
    event_type: str
    payload: dict | None
    created_at: datetime


class CommitmentAuditOut(BaseModel):
    commitment: CommitmentSummary
    citation: CitationOut | None
    extraction: ExtractionOut
    calendar_context: CalendarContextOut
    follow_ups: list[FollowUpOut]
    status_updates: list[StatusUpdateOut] = Field(default_factory=list)
    audit_events: list[AuditEventOut]


class UpdateCommitmentIn(BaseModel):
    description: str | None = None
    deadline_at: datetime | None = None


class UpdateStatusIn(BaseModel):
    status: CommitmentStatus
    note: str | None = None


class UpdateStatusOut(BaseModel):
    commitment_id: UUID
    previous_status: CommitmentStatus
    new_status: CommitmentStatus
    note: str | None


class ResolveDisputeIn(BaseModel):
    resolution: str
    new_status: CommitmentStatus | None = None


class RagCorpus(str, Enum):
    transcripts = "transcripts"
    commitments = "commitments"
    all = "all"


class RagSearchFilters(BaseModel):
    meeting_id: UUID | None = None
    owner_id: UUID | None = None
    speaker_label: str | None = None


class RagSearchIn(BaseModel):
    corpus: RagCorpus = RagCorpus.all
    query: str
    top_k: int = 5
    filters: RagSearchFilters = Field(default_factory=RagSearchFilters)


class RagResultMetadata(BaseModel):
    corpus: str
    meeting_id: str | None = None
    segment_index: int | None = None
    speaker_label: str | None = None
    start_ms: int | None = None
    end_ms: int | None = None
    commitment_id: str | None = None
    owner_id: str | None = None
    status: str | None = None
    deadline_at: str | None = None


class RagSearchResult(BaseModel):
    score: float
    text: str
    metadata: RagResultMetadata


class RagSearchOut(BaseModel):
    query: str
    results: list[RagSearchResult]


class RagIndexStatus(BaseModel):
    corpus: str
    path: str
    chunk_count: int
    last_built_at: datetime | None


class RagStatusOut(BaseModel):
    indexes: list[RagIndexStatus]


class RagIndexMeetingOut(BaseModel):
    corpus: str
    meeting_id: UUID
    chunks_indexed: int
    index_path: str


class RagIndexCommitmentOut(BaseModel):
    corpus: str
    commitment_id: UUID
    chunks_indexed: int
    index_path: str


class RagReindexIn(BaseModel):
    corpus: RagCorpus = RagCorpus.all


class RagReindexOut(BaseModel):
    corpus: str
    chunks_indexed: int
    duration_ms: int


class PersonCalendarOut(BaseModel):
    person_id: UUID
    synced_at: datetime | None
    events: list[CalendarEventOut]


class TeamMemberOut(BaseModel):
    id: UUID
    display_name: str
    email: str | None
    discord_user_id: str | None
    transcript_aliases: list[str] = Field(default_factory=list)
    created_at: datetime

    model_config = {"from_attributes": True}


class TeamListOut(BaseModel):
    members: list[TeamMemberOut]


class TeamMemberCreateIn(BaseModel):
    display_name: str
    email: str | None = None
    discord_user_id: str | None = None
    transcript_aliases: list[str] = Field(default_factory=list)


class TeamMemberUpdateIn(BaseModel):
    display_name: str | None = None
    email: str | None = None
    discord_user_id: str | None = None
    transcript_aliases: list[str] | None = None


class SpeakerConfirmCreateIn(BaseModel):
    transcript_label: str
    display_name: str
    email: str | None = None
    transcript_aliases: list[str] = Field(default_factory=list)


class PendingIdentityOut(BaseModel):
    commitment_id: UUID
    meeting_id: UUID
    description: str
    speaker_label: str | None
    deadline_at: datetime | None


class PendingIdentityListOut(BaseModel):
    items: list[PendingIdentityOut]


class DuplicatePairOut(BaseModel):
    commitment_a: CommitmentSummary
    commitment_b: CommitmentSummary


class DuplicatesOut(BaseModel):
    pairs: list[DuplicatePairOut]


class MergeCommitmentsIn(BaseModel):
    canonical_id: UUID
    duplicate_id: UUID


class MergeCommitmentsOut(BaseModel):
    canonical_id: UUID
    merged_id: UUID
    co_owner_id: UUID | None


class AssignOwnerIn(BaseModel):
    person_id: UUID

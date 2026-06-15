export type CommitmentStatus =
  | "pending_identity"
  | "open"
  | "on_track"
  | "approaching"
  | "due_today"
  | "overdue"
  | "completed"
  | "renegotiated"
  | "disputed"
  | "withdrawn";

export type ResolutionStatus =
  | "auto"
  | "confirmed"
  | "ambiguous"
  | "unresolved"
  | "blocked";

export type GraphNodeType = "commitment" | "person";
export type GraphEdgeType = "owns" | "blocked_by";
export type RagCorpus = "transcripts" | "commitments" | "all";

export interface MeetingSummary {
  id: string;
  title: string;
  occurred_at: string | null;
  calendar_event_id: string | null;
  discord_summary_sent_at?: string | null;
}

export interface TranscriptSegment {
  speaker_label: string;
  text: string;
  start_ms: number;
  end_ms: number;
  segment_index?: number;
}

export interface PersonRef {
  id: string;
  display_name: string;
  email?: string | null;
}

export interface CommitmentSummary {
  id: string;
  description: string;
  deadline_at: string | null;
  status: CommitmentStatus;
  owner?: PersonRef | string | null;
  meeting_id?: string | null;
  meeting_title?: string | null;
}

export interface SpeakerInfo {
  label: string;
  resolution_status: ResolutionStatus;
  person_id: string | null;
}

export interface MeetingDetailResponse {
  meeting: MeetingSummary;
  segments: TranscriptSegment[];
  commitments: CommitmentSummary[];
  speakers: SpeakerInfo[];
}

export interface UnresolvedSpeaker {
  label: string;
  status: ResolutionStatus;
}

export interface IngestResponse {
  meeting_id: string;
  segment_count: number;
  speaker_labels: string[];
  unresolved_speakers: UnresolvedSpeaker[];
  commitment_count: number;
  pending_identity_count: number;
}

export interface GraphNode {
  id: string;
  type: GraphNodeType;
  label: string;
  status?: CommitmentStatus;
  deadline_at?: string | null;
  speaker_label?: string | null;
  meeting_id?: string | null;
  meeting_title?: string | null;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: GraphEdgeType;
}

export interface GraphResponse {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface SpeakerCandidate {
  person_id: string;
  display_name: string;
  email: string | null;
  score: number;
}

export interface SpeakerResolution {
  transcript_label: string;
  resolution_status: ResolutionStatus;
  person_id: string | null;
  match_confidence: number;
  candidates: SpeakerCandidate[];
}

export interface SpeakersResponse {
  speakers: SpeakerResolution[];
}

export interface ConfirmSpeakerRequest {
  transcript_label: string;
  person_id: string;
}

export interface ConfirmSpeakerResponse {
  transcript_label: string;
  person_id: string;
  resolution_status: ResolutionStatus;
}

export interface AuditCitation {
  excerpt: string;
  speaker_label: string;
  segment_index: number | null;
}

export interface AuditExtraction {
  confidence: number | null;
  gemini_request_id: string | null;
  model: string | null;
}

export interface CalendarEvent {
  title: string;
  starts_at: string;
  ends_at: string;
  is_all_day: boolean;
}

export interface CalendarContext {
  events: CalendarEvent[];
  open_commitment_count_that_week: number;
}

export interface DiscordReply {
  text: string;
  created_at: string;
}

export interface FollowUpRecord {
  tone_level: number;
  draft_message: string;
  sent_at: string | null;
  discord_replies: DiscordReply[];
}

export interface AuditEvent {
  event_type: string;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface CommitmentAuditResponse {
  commitment: CommitmentSummary;
  citation: AuditCitation | null;
  extraction: AuditExtraction | null;
  calendar_context: CalendarContext | null;
  follow_ups: FollowUpRecord[];
  status_updates: StatusUpdateRecord[];
  audit_events: AuditEvent[];
}

export interface PersonCalendarResponse {
  person_id: string;
  synced_at: string;
  events: CalendarEvent[];
}

export interface RagSearchFilters {
  meeting_id?: string | null;
  owner_id?: string | null;
  speaker_label?: string | null;
}

export interface RagSearchRequest {
  corpus: RagCorpus;
  query: string;
  top_k: number;
  filters?: RagSearchFilters;
}

export interface RagResultMetadata {
  corpus: string;
  meeting_id?: string;
  segment_index?: number;
  speaker_label?: string;
  start_ms?: number;
  end_ms?: number;
  commitment_id?: string;
  owner_id?: string;
  status?: string;
  deadline_at?: string;
}

export interface RagSearchResult {
  score: number;
  text: string;
  metadata: RagResultMetadata;
}

export interface RagSearchResponse {
  query: string;
  results: RagSearchResult[];
}

export interface RagIndexStatus {
  corpus: string;
  path: string;
  chunk_count: number;
  last_built_at: string | null;
}

export interface RagStatusResponse {
  indexes: RagIndexStatus[];
}

export interface ResolveDisputeRequest {
  action: "confirm" | "withdraw";
  note?: string;
}

export interface ResolveDisputeResponse {
  commitment_id: string;
  status: CommitmentStatus;
}

export interface TeamMember {
  id: string;
  display_name: string;
  email: string | null;
  discord_user_id: string | null;
  transcript_aliases: string[];
  created_at: string;
}

export interface TeamListResponse {
  members: TeamMember[];
}

export interface TeamMemberCreateRequest {
  display_name: string;
  email?: string | null;
  discord_user_id?: string | null;
  transcript_aliases?: string[];
}

export interface TeamMemberUpdateRequest {
  display_name?: string | null;
  email?: string | null;
  discord_user_id?: string | null;
  transcript_aliases?: string[];
}

export interface ConfirmSpeakerCreateRequest {
  transcript_label: string;
  display_name: string;
  email?: string | null;
  transcript_aliases?: string[];
}

export interface PendingIdentityItem {
  commitment_id: string;
  meeting_id: string;
  description: string;
  speaker_label: string | null;
  deadline_at: string | null;
}

export interface PendingIdentityListResponse {
  items: PendingIdentityItem[];
}

export interface AssignOwnerRequest {
  person_id: string;
}

export interface ChannelSendResult {
  owner_id: string | null;
  owner_name: string | null;
  channel_id: string;
  status: "sent" | "skipped";
  reason: string | null;
  message_id: string | null;
}

export interface SendCommitmentsResponse {
  meeting_id: string;
  sent_count: number;
  skipped_count: number;
  sent_at: string;
  channel_results: ChannelSendResult[];
}

export interface MeetingListItem {
  id: string;
  title: string;
  occurred_at: string | null;
  source_type: string;
  commitment_count: number;
  discord_summary_sent_at: string | null;
  created_at: string;
}

export interface MeetingsListResponse {
  meetings: MeetingListItem[];
}

export interface UpdateStatusRequest {
  status: CommitmentStatus;
  note: string | null;
}

export interface UpdateStatusResponse {
  commitment_id: string;
  previous_status: CommitmentStatus;
  new_status: CommitmentStatus;
  note: string | null;
}

export interface StatusUpdateRecord {
  previous_status: CommitmentStatus;
  new_status: CommitmentStatus;
  note: string | null;
  created_at: string;
}

export interface UpdateCommitmentRequest {
  description?: string | null;
  deadline_at?: string | null;
}

export interface SendValidationMissing {
  commitment_id: string;
  reason: "no_owner" | "no_discord_id";
  description?: string;
  owner_name?: string;
}

export interface DiscordHealthResponse {
  connected: boolean;
  intent_message_content: boolean;
  bot_user: string | null;
  reason: string | null;
  stale: boolean;
}

export interface ApiError {
  detail: string;
}

export interface SendValidationErrorDetail {
  message: string;
  missing: SendValidationMissing[];
}

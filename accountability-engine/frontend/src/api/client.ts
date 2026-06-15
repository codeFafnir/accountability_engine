import type {
  AssignOwnerRequest,
  CommitmentAuditResponse,
  CommitmentSummary,
  ConfirmSpeakerCreateRequest,
  ConfirmSpeakerRequest,
  ConfirmSpeakerResponse,
  DiscordHealthResponse,
  GraphResponse,
  IngestResponse,
  MeetingDetailResponse,
  MeetingsListResponse,
  PendingIdentityListResponse,
  PersonCalendarResponse,
  RagSearchRequest,
  RagSearchResponse,
  RagStatusResponse,
  ResolveDisputeRequest,
  ResolveDisputeResponse,
  SendCommitmentsResponse,
  SpeakersResponse,
  TeamListResponse,
  TeamMember,
  TeamMemberCreateRequest,
  TeamMemberUpdateRequest,
  UpdateCommitmentRequest,
  UpdateStatusRequest,
  UpdateStatusResponse,
} from "../types";

const API_BASE = "/api/v1";

function apiKey(): string {
  return import.meta.env.VITE_API_KEY ?? "";
}

export class ApiRequestError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(message: string, status: number, detail: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-API-Key", apiKey());

  if (init.body !== undefined && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });

  if (!response.ok) {
    const body = (await response.json().catch(() => ({ detail: response.statusText }))) as {
      detail: unknown;
    };
    const detail = body.detail;
    const message =
      typeof detail === "string"
        ? detail
        : `Request failed: ${response.status}`;
    throw new ApiRequestError(message, response.status, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export const api = {
  getGraph(): Promise<GraphResponse> {
    return request<GraphResponse>("/graph");
  },

  ingestMeeting(formData: FormData): Promise<IngestResponse> {
    return request<IngestResponse>("/meetings/ingest", {
      method: "POST",
      body: formData,
    });
  },

  getMeeting(meetingId: string): Promise<MeetingDetailResponse> {
    return request<MeetingDetailResponse>(`/meetings/${meetingId}`);
  },

  listMeetings(): Promise<MeetingsListResponse> {
    return request<MeetingsListResponse>("/meetings");
  },

  deleteMeeting(meetingId: string): Promise<void> {
    return request<void>(`/meetings/${meetingId}`, { method: "DELETE" });
  },

  getSpeakers(meetingId: string): Promise<SpeakersResponse> {
    return request<SpeakersResponse>(`/meetings/${meetingId}/speakers`);
  },

  confirmSpeaker(
    meetingId: string,
    payload: ConfirmSpeakerRequest,
  ): Promise<ConfirmSpeakerResponse> {
    return request<ConfirmSpeakerResponse>(`/meetings/${meetingId}/speakers/confirm`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getCommitmentAudit(commitmentId: string): Promise<CommitmentAuditResponse> {
    return request<CommitmentAuditResponse>(`/commitments/${commitmentId}/audit`);
  },

  resolveDispute(
    commitmentId: string,
    payload: ResolveDisputeRequest,
  ): Promise<ResolveDisputeResponse> {
    return request<ResolveDisputeResponse>(`/commitments/${commitmentId}/resolve-dispute`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getPersonCalendar(personId: string): Promise<PersonCalendarResponse> {
    return request<PersonCalendarResponse>(`/people/${personId}/calendar`);
  },

  ragSearch(payload: RagSearchRequest): Promise<RagSearchResponse> {
    return request<RagSearchResponse>("/rag/search", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  ragStatus(): Promise<RagStatusResponse> {
    return request<RagStatusResponse>("/rag/status");
  },

  calendarConnectUrl(): string {
    return `${API_BASE}/oauth/google/connect`;
  },

  listTeam(): Promise<TeamListResponse> {
    return request<TeamListResponse>("/team");
  },

  createTeamMember(payload: TeamMemberCreateRequest): Promise<TeamMember> {
    return request<TeamMember>("/team", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deleteTeamMember(personId: string): Promise<void> {
    return request<void>(`/team/${personId}`, { method: "DELETE" });
  },

  updateTeamMember(personId: string, payload: TeamMemberUpdateRequest): Promise<TeamMember> {
    return request<TeamMember>(`/team/${personId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  confirmSpeakerCreate(
    meetingId: string,
    payload: ConfirmSpeakerCreateRequest,
  ): Promise<ConfirmSpeakerResponse> {
    return request<ConfirmSpeakerResponse>(`/meetings/${meetingId}/speakers/confirm-create`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listPendingIdentity(): Promise<PendingIdentityListResponse> {
    return request<PendingIdentityListResponse>("/commitments/pending-identity");
  },

  assignOwner(commitmentId: string, payload: AssignOwnerRequest): Promise<{ status: string }> {
    return request<{ status: string }>(`/commitments/${commitmentId}/assign-owner`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  sendCommitments(meetingId: string): Promise<SendCommitmentsResponse> {
    return request<SendCommitmentsResponse>(`/meetings/${meetingId}/send-commitments`, {
      method: "POST",
    });
  },

  updateCommitmentStatus(
    commitmentId: string,
    payload: UpdateStatusRequest,
  ): Promise<UpdateStatusResponse> {
    return request<UpdateStatusResponse>(`/commitments/${commitmentId}/status`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  updateCommitment(
    commitmentId: string,
    payload: UpdateCommitmentRequest,
  ): Promise<CommitmentSummary> {
    return request<CommitmentSummary>(`/commitments/${commitmentId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  getDiscordHealth(): Promise<DiscordHealthResponse> {
    return request<DiscordHealthResponse>("/health/discord");
  },
};

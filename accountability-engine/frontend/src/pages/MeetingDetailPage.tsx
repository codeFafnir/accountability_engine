import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api, ApiRequestError } from "../api/client";
import { CommitmentDrawer } from "../components/CommitmentDrawer";
import { SpeakerResolutionQueue } from "../components/SpeakerResolutionQueue";
import type { ChannelSendResult, CommitmentStatus, CommitmentSummary, SendCommitmentsResponse, SendValidationErrorDetail } from "../types";
import { formatDate, formatMs, statusBadgeClass, statusColor } from "../utils/status";

const STATUS_OPTIONS: CommitmentStatus[] = [
  "open",
  "on_track",
  "approaching",
  "due_today",
  "overdue",
  "completed",
  "renegotiated",
  "disputed",
  "withdrawn",
  "pending_identity",
];

function ownerLabel(owner: CommitmentSummary["owner"]): string {
  if (typeof owner === "string") {
    return owner;
  }
  if (owner && typeof owner === "object" && "display_name" in owner) {
    return owner.display_name;
  }
  return "Unknown owner";
}

interface CommitmentCardProps {
  commitment: CommitmentSummary;
  onSelect: () => void;
  onStatusUpdated: () => void;
}

function CommitmentCard({ commitment, onSelect, onStatusUpdated }: CommitmentCardProps): JSX.Element {
  const [newStatus, setNewStatus] = useState<CommitmentStatus>(commitment.status);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [statusError, setStatusError] = useState<string | null>(null);

  const [editing, setEditing] = useState(false);
  const [editDescription, setEditDescription] = useState(commitment.description);
  const [editDeadline, setEditDeadline] = useState(
    commitment.deadline_at ? commitment.deadline_at.split("T")[0] : "",
  );
  const [editSaving, setEditSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  useEffect(() => {
    setNewStatus(commitment.status);
  }, [commitment.status]);

  useEffect(() => {
    setEditDescription(commitment.description);
    setEditDeadline(commitment.deadline_at ? commitment.deadline_at.split("T")[0] : "");
  }, [commitment.description, commitment.deadline_at]);

  const handleUpdateStatus = (): void => {
    if (newStatus === commitment.status || saving) {
      return;
    }
    setSaving(true);
    setStatusError(null);
    api
      .updateCommitmentStatus(commitment.id, { status: newStatus, note: note.trim() || null })
      .then(() => {
        setNote("");
        onStatusUpdated();
      })
      .catch((err: Error) => setStatusError(err.message))
      .finally(() => setSaving(false));
  };

  const handleSaveEdit = (): void => {
    if (editSaving) return;
    setEditSaving(true);
    setEditError(null);
    api
      .updateCommitment(commitment.id, {
        description: editDescription.trim() || undefined,
        deadline_at: editDeadline ? `${editDeadline}T00:00:00Z` : null,
      })
      .then(() => {
        setEditing(false);
        onStatusUpdated();
      })
      .catch((err: Error) => setEditError(err.message))
      .finally(() => setEditSaving(false));
  };

  return (
    <li
      style={{
        padding: "0.75rem",
        background: "#f9fafb",
        border: "1px solid #e5e7eb",
        borderRadius: 6,
      }}
    >
      {editing ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <textarea
            className="input"
            value={editDescription}
            onChange={(e) => setEditDescription(e.target.value)}
            rows={3}
            style={{ fontSize: "0.9rem", resize: "vertical" }}
          />
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <label style={{ fontSize: "0.8rem", color: "#555" }}>Deadline:</label>
            <input
              className="input"
              type="date"
              value={editDeadline}
              onChange={(e) => setEditDeadline(e.target.value)}
              style={{ fontSize: "0.85rem" }}
            />
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              disabled={editSaving}
              onClick={handleSaveEdit}
            >
              {editSaving ? "Saving…" : "Save"}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setEditing(false)}
            >
              Cancel
            </button>
            {editError && (
              <span style={{ fontSize: "0.8rem", color: "#dc2626" }}>{editError}</span>
            )}
          </div>
        </div>
      ) : (
        <button
          type="button"
          onClick={onSelect}
          style={{
            width: "100%",
            textAlign: "left",
            padding: 0,
            background: "none",
            border: "none",
            cursor: "pointer",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", gap: 8, marginBottom: 4 }}>
            <span style={{ fontWeight: 500, fontSize: "0.9rem" }}>{commitment.description}</span>
            <span className={statusBadgeClass(statusColor(commitment.status))}>
              {commitment.status.replace(/_/g, " ")}
            </span>
          </div>
          <div style={{ fontSize: "0.8rem", color: "#666" }}>
            {ownerLabel(commitment.owner)}
            {commitment.deadline_at && ` · due ${formatDate(commitment.deadline_at)}`}
            {commitment.meeting_title && (
              <span
                style={{
                  marginLeft: 8,
                  background: "#eff6ff",
                  color: "#1d4ed8",
                  border: "1px solid #bfdbfe",
                  borderRadius: 4,
                  padding: "1px 6px",
                  fontSize: "0.75rem",
                }}
              >
                {commitment.meeting_title}
              </span>
            )}
          </div>
        </button>
      )}

      <div
        style={{
          marginTop: 10,
          paddingTop: 10,
          borderTop: "1px solid #e5e7eb",
          display: "flex",
          flexDirection: "column",
          gap: 8,
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          {!editing && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setEditing(true)}
            >
              Edit
            </button>
          )}
          {commitment.status !== "completed" && (
            <button
              type="button"
              className="btn btn-sm"
              disabled={saving}
              onClick={() => setNewStatus("completed")}
            >
              Mark Complete
            </button>
          )}
          <select
            className="input"
            value={newStatus}
            onChange={(event) => setNewStatus(event.target.value as CommitmentStatus)}
            style={{ fontSize: "0.85rem", padding: "0.35rem 0.5rem" }}
          >
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </div>
        <input
          className="input"
          type="text"
          placeholder="Note (optional) — e.g. confirmed in standup"
          value={note}
          onChange={(event) => setNote(event.target.value)}
          style={{ fontSize: "0.85rem" }}
        />
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <button
            type="button"
            className="btn btn-sm btn-primary"
            disabled={saving || newStatus === commitment.status}
            onClick={handleUpdateStatus}
          >
            {saving ? "Updating…" : "Update status"}
          </button>
          {statusError && (
            <span style={{ fontSize: "0.8rem", color: "#dc2626" }}>{statusError}</span>
          )}
        </div>
      </div>
    </li>
  );
}

export function MeetingDetailPage(): JSX.Element {
  const { meetingId } = useParams<{ meetingId: string }>();
  const [meeting, setMeeting] = useState<Awaited<ReturnType<typeof api.getMeeting>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedCommitmentId, setSelectedCommitmentId] = useState<string | null>(null);
  const [sendingCommitments, setSendingCommitments] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [sendValidationError, setSendValidationError] = useState<SendValidationErrorDetail | null>(null);
  const [lastSendResult, setLastSendResult] = useState<SendCommitmentsResponse | null>(null);

  const loadMeeting = (): void => {
    if (!meetingId) {
      return;
    }
    setLoading(true);
    setError(null);
    api
      .getMeeting(meetingId)
      .then(setMeeting)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadMeeting();
  }, [meetingId]);

  const handleSendCommitments = (): void => {
    if (!meetingId || sendingCommitments) {
      return;
    }
    setSendingCommitments(true);
    setSendError(null);
    setSendValidationError(null);
    setLastSendResult(null);
    api
      .sendCommitments(meetingId)
      .then((result: SendCommitmentsResponse) => {
        setLastSendResult(result);
        loadMeeting();
      })
      .catch((err: unknown) => {
        if (err instanceof ApiRequestError && err.status === 422) {
          const detail = err.detail as SendValidationErrorDetail;
          setSendValidationError(detail);
        } else {
          setSendError(err instanceof Error ? err.message : "Send failed");
        }
      })
      .finally(() => setSendingCommitments(false));
  };

  if (!meetingId) {
    return <div className="error-banner">Missing meeting ID.</div>;
  }

  if (loading) {
    return <p className="empty-state">Loading meeting…</p>;
  }

  if (error) {
    return <div className="error-banner">{error}</div>;
  }

  if (!meeting) {
    return <p className="empty-state">Meeting not found.</p>;
  }

  return (
    <div className="page">
      <div className="page-header">
        <Link to="/meetings" style={{ fontSize: "0.85rem", color: "#666", marginBottom: 4 }}>
          ← Meetings
        </Link>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
          <div>
            <h1>{meeting.meeting.title}</h1>
            <p>{formatDate(meeting.meeting.occurred_at)}</p>
          </div>
          <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 8 }}>
            {meeting.meeting.discord_summary_sent_at && (
              <span
                style={{
                  fontSize: "0.85rem",
                  color: "#059669",
                  background: "#ecfdf5",
                  border: "1px solid #a7f3d0",
                  borderRadius: 6,
                  padding: "0.5rem 0.75rem",
                }}
              >
                Sent to Discord · {formatDate(meeting.meeting.discord_summary_sent_at)}
              </span>
            )}
            {meeting.commitments.length > 0 && (
              <button
                type="button"
                onClick={handleSendCommitments}
                disabled={sendingCommitments}
                style={{
                  padding: "0.5rem 1rem",
                  background: sendingCommitments ? "#9ca3af" : "#5865f2",
                  color: "#fff",
                  border: "none",
                  borderRadius: 6,
                  cursor: sendingCommitments ? "not-allowed" : "pointer",
                  fontWeight: 500,
                }}
              >
                {sendingCommitments
                  ? "Sending…"
                  : meeting.meeting.discord_summary_sent_at
                  ? "Resend remaining"
                  : "Send to Discord"}
              </button>
            )}
            {lastSendResult && (
              <div style={{ fontSize: "0.8rem", color: "#374151", textAlign: "right" }}>
                {lastSendResult.sent_count > 0
                  ? `✓ Sent ${lastSendResult.sent_count} message${lastSendResult.sent_count !== 1 ? "s" : ""}.`
                  : "No new messages sent."}
                {lastSendResult.skipped_count > 0 && (
                  <span style={{ color: "#6b7280" }}>
                    {" "}Skipped {lastSendResult.skipped_count}
                    {lastSendResult.channel_results
                      .filter((r: ChannelSendResult) => r.status === "skipped")
                      .map((r: ChannelSendResult) => ` (${r.owner_name ?? "unknown"}: ${r.reason ?? "skipped"})`)
                      .join("")}
                  </span>
                )}
              </div>
            )}
            {sendError && (
              <span style={{ fontSize: "0.8rem", color: "#dc2626" }}>{sendError}</span>
            )}
            {sendValidationError && (
              <div
                style={{
                  fontSize: "0.8rem",
                  color: "#92400e",
                  background: "#fffbeb",
                  border: "1px solid #fcd34d",
                  borderRadius: 6,
                  padding: "0.6rem 0.75rem",
                  maxWidth: 360,
                  textAlign: "left",
                }}
              >
                <strong>{sendValidationError.message}</strong>
                <ul style={{ margin: "4px 0 4px 16px", padding: 0 }}>
                  {sendValidationError.missing.map((m) => (
                    <li key={m.commitment_id}>
                      {m.reason === "no_owner"
                        ? `"${m.description}" — no owner assigned`
                        : `${m.owner_name} — no Discord ID`}
                    </li>
                  ))}
                </ul>
                <Link to="/team" style={{ color: "#b45309", fontWeight: 500 }}>
                  → Go to Team to add teammates
                </Link>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="grid-2">
        <SpeakerResolutionQueue meetingId={meetingId} onResolved={loadMeeting} />

        <section className="card">
          <div className="card-title">Commitments ({meeting.commitments.length})</div>
          {meeting.commitments.length === 0 ? (
            <p className="empty-state">No commitments extracted.</p>
          ) : (
            <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
              {meeting.commitments.map((commitment) => (
                <CommitmentCard
                  key={commitment.id}
                  commitment={commitment}
                  onSelect={() => setSelectedCommitmentId(commitment.id)}
                  onStatusUpdated={loadMeeting}
                />
              ))}
            </ul>
          )}
        </section>
      </div>

      <section className="card">
        <div className="card-title">Transcript ({meeting.segments.length} segments)</div>
        <div style={{ maxHeight: 400, overflow: "auto", display: "flex", flexDirection: "column", gap: 8 }}>
          {meeting.segments.map((segment, index) => (
            <div
              key={`${segment.start_ms}-${index}`}
              style={{ fontSize: "0.85rem", padding: "0.5rem 0", borderBottom: "1px solid #f3f4f6" }}
            >
              <div style={{ color: "#666", fontSize: "0.75rem", marginBottom: 2 }}>
                {formatMs(segment.start_ms)} · {segment.speaker_label}
              </div>
              <p style={{ margin: 0 }}>{segment.text}</p>
            </div>
          ))}
        </div>
      </section>

      <CommitmentDrawer
        commitmentId={selectedCommitmentId}
        onClose={() => setSelectedCommitmentId(null)}
      />
    </div>
  );
}

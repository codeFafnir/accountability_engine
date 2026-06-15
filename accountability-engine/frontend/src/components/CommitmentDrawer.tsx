import { useEffect, useState } from "react";

import { api, ApiRequestError } from "../api/client";
import type { CommitmentAuditResponse, CommitmentStatus } from "../types";
import { formatDate, statusBadgeClass, statusColor } from "../utils/status";
import { CalendarContextPanel } from "./CalendarContextPanel";
import { FollowUpTimeline } from "./FollowUpTimeline";

interface CommitmentDrawerProps {
  commitmentId: string | null;
  onClose: () => void;
  onUpdated?: () => void;
}

// Actions available from each status. Only the actions that make sense for a
// given current status are shown so there are never no-op buttons.
const STATUS_ACTIONS: Partial<Record<CommitmentStatus, Array<{ label: string; next: CommitmentStatus; variant: "primary" | "danger" | "default" }>>> = {
  open:             [{ label: "Mark as done", next: "completed", variant: "primary" }, { label: "Withdraw", next: "withdrawn", variant: "danger" }],
  on_track:         [{ label: "Mark as done", next: "completed", variant: "primary" }, { label: "Withdraw", next: "withdrawn", variant: "danger" }],
  approaching:      [{ label: "Mark as done", next: "completed", variant: "primary" }, { label: "Withdraw", next: "withdrawn", variant: "danger" }],
  due_today:        [{ label: "Mark as done", next: "completed", variant: "primary" }, { label: "Withdraw", next: "withdrawn", variant: "danger" }],
  overdue:          [{ label: "Mark as done", next: "completed", variant: "primary" }, { label: "Withdraw", next: "withdrawn", variant: "danger" }],
  renegotiated:     [{ label: "Mark as done", next: "completed", variant: "primary" }, { label: "Reopen", next: "open", variant: "default" }],
  completed:        [{ label: "Reopen", next: "open", variant: "default" }],
  withdrawn:        [{ label: "Reopen", next: "open", variant: "default" }],
  disputed:         [{ label: "Reopen", next: "open", variant: "default" }],
  // pending_identity: no actions — must resolve speaker first
};

export function CommitmentDrawer({ commitmentId, onClose, onUpdated }: CommitmentDrawerProps): JSX.Element | null {
  const [audit, setAudit] = useState<CommitmentAuditResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Action state
  const [actionNote, setActionNote] = useState("");
  const [actionSaving, setActionSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  function fetchAudit(id: string): void {
    setLoading(true);
    setError(null);
    api
      .getCommitmentAudit(id)
      .then(setAudit)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    if (!commitmentId) {
      setAudit(null);
      setActionNote("");
      setActionError(null);
      return;
    }
    fetchAudit(commitmentId);
  }, [commitmentId]);

  function handleStatusAction(next: CommitmentStatus): void {
    if (!commitmentId || actionSaving) return;
    setActionSaving(true);
    setActionError(null);
    api
      .updateCommitmentStatus(commitmentId, { status: next, note: actionNote.trim() || null })
      .then(() => {
        setActionNote("");
        fetchAudit(commitmentId);
        onUpdated?.();
      })
      .catch((err: Error | ApiRequestError) => setActionError(err.message))
      .finally(() => setActionSaving(false));
  }

  if (!commitmentId) {
    return null;
  }

  const color = audit ? statusColor(audit.commitment.status) : "gray";

  return (
    <div
      style={{
        position: "fixed",
        top: 0,
        right: 0,
        width: 420,
        maxWidth: "100vw",
        height: "100vh",
        background: "#fff",
        borderLeft: "1px solid #e5e7eb",
        boxShadow: "-4px 0 24px rgba(0,0,0,0.08)",
        zIndex: 100,
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div
        style={{
          padding: "1rem 1.25rem",
          borderBottom: "1px solid #e5e7eb",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <h2 style={{ fontSize: "1rem", fontWeight: 600 }}>Commitment Audit</h2>
        <button type="button" className="btn btn-sm" onClick={onClose}>
          Close
        </button>
      </div>

      <div style={{ flex: 1, overflow: "auto", padding: "1.25rem", display: "flex", flexDirection: "column", gap: "1.25rem" }}>
        {loading && <p className="empty-state">Loading audit trail…</p>}
        {error && <div className="error-banner">{error}</div>}

        {audit && (
          <>
            <section>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                <span className={statusBadgeClass(color)}>{audit.commitment.status.replace(/_/g, " ")}</span>
                <span style={{ fontSize: "0.85rem", color: "#666" }}>
                  Due {formatDate(audit.commitment.deadline_at)}
                </span>
              </div>
              <p style={{ fontSize: "0.95rem", lineHeight: 1.5 }}>{audit.commitment.description}</p>
              {audit.commitment.owner && (
                <p style={{ fontSize: "0.85rem", color: "#666", marginTop: 8 }}>
                  Owner: {typeof audit.commitment.owner === "string"
                    ? audit.commitment.owner
                    : audit.commitment.owner.display_name}
                </p>
              )}
              {audit.commitment.meeting_title && (
                <p style={{ fontSize: "0.8rem", color: "#1d4ed8", marginTop: 6 }}>
                  Meeting:{" "}
                  <span
                    style={{
                      background: "#eff6ff",
                      border: "1px solid #bfdbfe",
                      borderRadius: 4,
                      padding: "1px 6px",
                    }}
                  >
                    {audit.commitment.meeting_title}
                  </span>
                </p>
              )}
            </section>

            {/* ── Actions ────────────────────────────────────────────── */}
            {(() => {
              const actions = STATUS_ACTIONS[audit.commitment.status];
              if (!actions) {
                // pending_identity
                return (
                  <section className="card">
                    <div className="card-title">Actions</div>
                    <p style={{ fontSize: "0.85rem", color: "#888" }}>
                      Resolve the speaker identity first, then you can close this commitment.
                    </p>
                  </section>
                );
              }
              return (
                <section className="card">
                  <div className="card-title">Actions</div>
                  <textarea
                    value={actionNote}
                    onChange={(e) => setActionNote(e.target.value)}
                    placeholder="Optional note (e.g. merged PR #42)"
                    rows={2}
                    style={{ width: "100%", fontSize: "0.85rem", padding: "0.4rem", borderRadius: 4, border: "1px solid #d1d5db", resize: "vertical", boxSizing: "border-box" }}
                  />
                  <div style={{ display: "flex", gap: 8, marginTop: 8, flexWrap: "wrap" }}>
                    {actions.map(({ label, next, variant }) => (
                      <button
                        key={next}
                        type="button"
                        disabled={actionSaving}
                        onClick={() => handleStatusAction(next)}
                        className={variant === "primary" ? "btn btn-primary btn-sm" : variant === "danger" ? "btn btn-danger btn-sm" : "btn btn-sm"}
                      >
                        {actionSaving ? "Saving…" : label}
                      </button>
                    ))}
                  </div>
                  {actionError && (
                    <p style={{ fontSize: "0.8rem", color: "#dc2626", marginTop: 6 }}>{actionError}</p>
                  )}
                </section>
              );
            })()}

            {audit.citation && (
              <section className="card">
                <div className="card-title">Transcript Citation</div>
                <blockquote
                  style={{
                    margin: 0,
                    padding: "0.75rem",
                    background: "#f9fafb",
                    borderLeft: "3px solid #d1d5db",
                    fontSize: "0.9rem",
                    fontStyle: "italic",
                  }}
                >
                  {audit.citation.excerpt}
                </blockquote>
                <p style={{ fontSize: "0.8rem", color: "#666", marginTop: 8 }}>
                  {audit.citation.speaker_label}
                  {audit.citation.segment_index !== null && ` · segment ${audit.citation.segment_index}`}
                </p>
              </section>
            )}

            {audit.extraction && (
              <section className="card">
                <div className="card-title">Extraction</div>
                <dl style={{ margin: 0, fontSize: "0.85rem", display: "grid", gridTemplateColumns: "auto 1fr", gap: "0.35rem 1rem" }}>
                  <dt style={{ color: "#666" }}>Confidence</dt>
                  <dd>{audit.extraction.confidence?.toFixed(2) ?? "—"}</dd>
                  <dt style={{ color: "#666" }}>Model</dt>
                  <dd>{audit.extraction.model ?? "—"}</dd>
                  <dt style={{ color: "#666" }}>Request ID</dt>
                  <dd style={{ wordBreak: "break-all" }}>{audit.extraction.gemini_request_id ?? "—"}</dd>
                </dl>
              </section>
            )}

            {audit.commitment.owner &&
              typeof audit.commitment.owner === "object" &&
              audit.calendar_context && (
              <CalendarContextPanel
                personId={audit.commitment.owner.id}
                context={audit.calendar_context}
              />
            )}

            <FollowUpTimeline followUps={audit.follow_ups} />

            {(audit.status_updates ?? []).length > 0 && (
              <section className="card">
                <div className="card-title">Status History</div>
                <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
                  {(audit.status_updates ?? []).map((update, index) => (
                    <li
                      key={`${update.created_at}-${index}`}
                      style={{ fontSize: "0.85rem", borderBottom: "1px solid #f3f4f6", paddingBottom: 8 }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <span className={statusBadgeClass(statusColor(update.previous_status))}>
                          {update.previous_status.replace(/_/g, " ")}
                        </span>
                        <span style={{ color: "#888" }}>→</span>
                        <span className={statusBadgeClass(statusColor(update.new_status))}>
                          {update.new_status.replace(/_/g, " ")}
                        </span>
                      </div>
                      <div style={{ color: "#666", fontSize: "0.8rem", marginTop: 4 }}>
                        {formatDate(update.created_at)}
                      </div>
                      {update.note && (
                        <p style={{ margin: "6px 0 0", fontSize: "0.85rem", color: "#444" }}>{update.note}</p>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {audit.audit_events.length > 0 && (
              <section className="card">
                <div className="card-title">Audit Events</div>
                <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
                  {audit.audit_events.map((event, index) => (
                    <li
                      key={`${event.event_type}-${event.created_at}-${index}`}
                      style={{ fontSize: "0.85rem", borderBottom: "1px solid #f3f4f6", paddingBottom: 8 }}
                    >
                      <div style={{ fontWeight: 500 }}>{event.event_type}</div>
                      <div style={{ color: "#666", fontSize: "0.8rem" }}>{formatDate(event.created_at)}</div>
                      {event.payload && (
                        <pre
                          style={{
                            margin: "6px 0 0",
                            padding: 8,
                            background: "#f9fafb",
                            borderRadius: 4,
                            fontSize: "0.75rem",
                            overflow: "auto",
                          }}
                        >
                          {JSON.stringify(event.payload, null, 2)}
                        </pre>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </div>
    </div>
  );
}

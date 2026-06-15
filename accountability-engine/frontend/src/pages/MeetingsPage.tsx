import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { MeetingListItem } from "../types";
import { formatDate } from "../utils/status";

export function MeetingsPage(): JSX.Element {
  const [meetings, setMeetings] = useState<MeetingListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<MeetingListItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadMeetings = useCallback(() => {
    setLoading(true);
    setError(null);
    api
      .listMeetings()
      .then((data) => setMeetings(data.meetings))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadMeetings();
  }, [loadMeetings]);

  const handleDeleteConfirm = (): void => {
    if (!pendingDelete || deleting) {
      return;
    }
    setDeleting(true);
    setError(null);
    api
      .deleteMeeting(pendingDelete.id)
      .then(() => {
        setPendingDelete(null);
        loadMeetings();
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setDeleting(false));
  };

  return (
    <div className="page">
      <div className="page-header" style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div>
          <h1>Meetings</h1>
          <p>All ingested transcripts and their extracted commitments.</p>
        </div>
        <Link to="/ingest" className="btn btn-primary btn-sm">
          Ingest new
        </Link>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <section className="card">
        <div className="card-title">Ingested meetings ({meetings.length})</div>
        {loading && <p className="empty-state">Loading meetings…</p>}
        {!loading && meetings.length === 0 && (
          <p className="empty-state">No meetings ingested yet. Upload a VTT from the Ingest tab.</p>
        )}
        {!loading && meetings.length > 0 && (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.9rem" }}>
              <thead>
                <tr style={{ borderBottom: "1px solid #e5e7eb", textAlign: "left" }}>
                  <th style={{ padding: "0.5rem 0.75rem", fontWeight: 600, color: "#666" }}>Title</th>
                  <th style={{ padding: "0.5rem 0.75rem", fontWeight: 600, color: "#666" }}>Date</th>
                  <th style={{ padding: "0.5rem 0.75rem", fontWeight: 600, color: "#666" }}>Commitments</th>
                  <th style={{ padding: "0.5rem 0.75rem", fontWeight: 600, color: "#666" }}>Discord</th>
                  <th style={{ padding: "0.5rem 0.75rem", fontWeight: 600, color: "#666" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {meetings.map((meeting) => (
                  <tr key={meeting.id} style={{ borderBottom: "1px solid #f3f4f6" }}>
                    <td style={{ padding: "0.75rem" }}>
                      <Link to={`/meetings/${meeting.id}`} style={{ fontWeight: 500, textDecoration: "underline" }}>
                        {meeting.title}
                      </Link>
                    </td>
                    <td style={{ padding: "0.75rem", color: "#666" }}>{formatDate(meeting.occurred_at ?? meeting.created_at)}</td>
                    <td style={{ padding: "0.75rem" }}>{meeting.commitment_count}</td>
                    <td style={{ padding: "0.75rem" }}>
                      {meeting.discord_summary_sent_at ? (
                        <span style={{ color: "#059669", fontSize: "0.85rem" }}>Sent</span>
                      ) : (
                        <span style={{ color: "#888", fontSize: "0.85rem" }}>Not sent</span>
                      )}
                    </td>
                    <td style={{ padding: "0.75rem" }}>
                      <div style={{ display: "flex", gap: 8 }}>
                        <Link to={`/meetings/${meeting.id}`} className="btn btn-sm">
                          View
                        </Link>
                        <button
                          type="button"
                          className="btn btn-sm btn-danger"
                          onClick={() => setPendingDelete(meeting)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {pendingDelete && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.4)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 200,
            padding: "1rem",
          }}
          onClick={() => !deleting && setPendingDelete(null)}
        >
          <div
            className="card"
            style={{ maxWidth: 440, width: "100%" }}
            onClick={(event) => event.stopPropagation()}
          >
            <h2 style={{ fontSize: "1.1rem", fontWeight: 600, marginBottom: 8 }}>Delete meeting?</h2>
            <p style={{ fontSize: "0.9rem", color: "#444", marginBottom: 4 }}>
              <strong>{pendingDelete.title}</strong>
            </p>
            <p style={{ fontSize: "0.85rem", color: "#666", marginBottom: 16 }}>
              {formatDate(pendingDelete.occurred_at ?? pendingDelete.created_at)} · {pendingDelete.commitment_count} commitments
            </p>
            <p style={{ fontSize: "0.9rem", color: "#991b1b", marginBottom: 20, lineHeight: 1.5 }}>
              This will permanently delete the meeting, all extracted commitments, follow-ups, and transcript data.
              This action cannot be undone.
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button
                type="button"
                className="btn btn-sm"
                disabled={deleting}
                onClick={() => setPendingDelete(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-sm btn-danger"
                disabled={deleting}
                onClick={handleDeleteConfirm}
              >
                {deleting ? "Deleting…" : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

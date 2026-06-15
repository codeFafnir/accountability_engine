import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { IngestResponse } from "../types";

export function IngestPage(): JSX.Element {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [occurredAt, setOccurredAt] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<IngestResponse | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (!file) {
      setError("Please select a VTT file.");
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    const formData = new FormData();
    formData.append("file", file);
    if (title.trim()) {
      formData.append("title", title.trim());
    }
    if (occurredAt) {
      formData.append("occurred_at", new Date(occurredAt).toISOString());
    }

    try {
      const response = await api.ingestMeeting(formData);
      setResult(response);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page" style={{ maxWidth: 560 }}>
      <div className="page-header">
        <h1>Ingest Meeting</h1>
        <p>
          Upload a Zoom VTT transcript to extract commitments.{" "}
          <Link to="/team" style={{ textDecoration: "underline" }}>
            Add your team first
          </Link>{" "}
          so speakers match automatically.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="card" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <div className="form-group">
          <label htmlFor="vtt-file">VTT file</label>
          <input
            id="vtt-file"
            type="file"
            accept=".vtt,text/vtt"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            required
          />
        </div>

        <div className="form-group">
          <label htmlFor="meeting-title">Title (optional)</label>
          <input
            id="meeting-title"
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Sprint planning"
          />
        </div>

        <div className="form-group">
          <label htmlFor="occurred-at">Occurred at (optional)</label>
          <input
            id="occurred-at"
            type="datetime-local"
            value={occurredAt}
            onChange={(e) => setOccurredAt(e.target.value)}
          />
        </div>

        {error && <div className="error-banner">{error}</div>}

        <button type="submit" className="btn btn-primary" disabled={loading || !file}>
          {loading ? "Uploading…" : "Upload & extract"}
        </button>
      </form>

      {result && (
        <div className="success-banner" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <strong>Ingest complete</strong>
          <span>
            {result.segment_count} segments · {result.commitment_count} commitments ·{" "}
            {result.pending_identity_count} pending identity
          </span>
          {result.unresolved_speakers.length > 0 && (
            <span>{result.unresolved_speakers.length} unresolved speaker(s)</span>
          )}
          <button
            type="button"
            className="btn btn-sm btn-primary"
            style={{ alignSelf: "flex-start", marginTop: 4 }}
            onClick={() => navigate(`/meetings/${result.meeting_id}`)}
          >
            View meeting
          </button>
        </div>
      )}
    </div>
  );
}

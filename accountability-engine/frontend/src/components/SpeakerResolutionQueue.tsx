import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { SpeakerResolution, TeamMember } from "../types";

interface SpeakerResolutionQueueProps {
  meetingId: string;
  onResolved?: () => void;
}

export function SpeakerResolutionQueue({
  meetingId,
  onResolved,
}: SpeakerResolutionQueueProps): JSX.Element {
  const [speakers, setSpeakers] = useState<SpeakerResolution[]>([]);
  const [team, setTeam] = useState<TeamMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [newNames, setNewNames] = useState<Record<string, string>>({});

  const loadSpeakers = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([api.getSpeakers(meetingId), api.listTeam()])
      .then(([speakerData, teamData]) => {
        setSpeakers(speakerData.speakers);
        setTeam(teamData.members);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [meetingId]);

  useEffect(() => {
    loadSpeakers();
  }, [loadSpeakers]);

  const pending = speakers.filter(
    (s) =>
      s.resolution_status === "ambiguous" ||
      s.resolution_status === "unresolved" ||
      s.resolution_status === "blocked",
  );

  const handleConfirm = async (label: string, personId: string): Promise<void> => {
    setConfirming(label);
    try {
      await api.confirmSpeaker(meetingId, { transcript_label: label, person_id: personId });
      loadSpeakers();
      onResolved?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Confirmation failed");
    } finally {
      setConfirming(null);
    }
  };

  const handleCreateAndConfirm = async (label: string): Promise<void> => {
    const displayName = (newNames[label] || label).trim();
    if (!displayName) {
      return;
    }
    setConfirming(label);
    try {
      await api.confirmSpeakerCreate(meetingId, {
        transcript_label: label,
        display_name: displayName,
        transcript_aliases: [label],
      });
      loadSpeakers();
      onResolved?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setConfirming(null);
    }
  };

  const candidateList = (speaker: SpeakerResolution): TeamMember[] => {
    if (speaker.candidates.length > 0) {
      return speaker.candidates.map((c) => ({
        id: c.person_id,
        display_name: c.display_name,
        email: c.email,
        discord_user_id: null,
        transcript_aliases: [],
        created_at: "",
      }));
    }
    return team;
  };

  return (
    <section className="card">
      <div className="card-title">Speaker Resolution</div>
      {loading && <p className="empty-state">Loading speakers…</p>}
      {error && <div className="error-banner">{error}</div>}

      {!loading && pending.length === 0 && (
        <p className="empty-state">All speakers resolved.</p>
      )}

      {!loading && team.length === 0 && pending.length > 0 && (
        <p style={{ fontSize: "0.85rem", color: "#666", marginBottom: 12 }}>
          <Link to="/team">Set up your team</Link> for faster matching on future uploads.
        </p>
      )}

      {!loading && pending.length > 0 && (
        <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 12 }}>
          {pending.map((speaker) => (
            <li
              key={speaker.transcript_label}
              style={{ padding: "0.75rem", background: "#f9fafb", borderRadius: 6 }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <span style={{ fontWeight: 500 }}>{speaker.transcript_label}</span>
                <span className="badge badge-gray">{speaker.resolution_status}</span>
              </div>

              {candidateList(speaker).length > 0 ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 8 }}>
                  {candidateList(speaker).map((member) => (
                    <button
                      key={member.id}
                      type="button"
                      className="btn btn-sm"
                      disabled={confirming === speaker.transcript_label}
                      onClick={() => handleConfirm(speaker.transcript_label, member.id)}
                      style={{ justifyContent: "flex-start", textAlign: "left" }}
                    >
                      {member.display_name}
                      {member.email && ` (${member.email})`}
                    </button>
                  ))}
                </div>
              ) : (
                <p style={{ fontSize: "0.85rem", color: "#666", margin: "0 0 8px" }}>
                  No team members yet.
                </p>
              )}

              <div style={{ display: "flex", gap: 8 }}>
                <input
                  className="input"
                  style={{ flex: 1, fontSize: "0.85rem" }}
                  placeholder="Create new person"
                  value={newNames[speaker.transcript_label] ?? speaker.transcript_label}
                  onChange={(e) =>
                    setNewNames({ ...newNames, [speaker.transcript_label]: e.target.value })
                  }
                />
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  disabled={confirming === speaker.transcript_label}
                  onClick={() => handleCreateAndConfirm(speaker.transcript_label)}
                >
                  Create
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {!loading && speakers.length > 0 && pending.length < speakers.length && (
        <div style={{ marginTop: 12, fontSize: "0.85rem", color: "#666" }}>
          {speakers.length - pending.length} of {speakers.length} speakers confirmed
        </div>
      )}
    </section>
  );
}

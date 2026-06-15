import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { PendingIdentityItem, TeamMember } from "../types";

interface PendingIdentityPanelProps {
  onResolved?: () => void;
  onSelect?: (commitmentId: string) => void;
}

export function PendingIdentityPanel({
  onResolved,
  onSelect,
}: PendingIdentityPanelProps): JSX.Element {
  const [items, setItems] = useState<PendingIdentityItem[]>([]);
  const [team, setTeam] = useState<TeamMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [assigning, setAssigning] = useState<string | null>(null);
  const [createForms, setCreateForms] = useState<Record<string, string>>({});

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([api.listPendingIdentity(), api.listTeam()])
      .then(([pending, teamData]) => {
        setItems(pending.items);
        setTeam(teamData.members);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const assignOwner = async (commitmentId: string, personId: string): Promise<void> => {
    setAssigning(commitmentId);
    try {
      await api.assignOwner(commitmentId, { person_id: personId });
      load();
      onResolved?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assign failed");
    } finally {
      setAssigning(null);
    }
  };

  const createAndAssign = async (item: PendingIdentityItem): Promise<void> => {
    const name = (createForms[item.commitment_id] || item.speaker_label || "").trim();
    if (!name) {
      return;
    }
    setAssigning(item.commitment_id);
    try {
      const member = await api.createTeamMember({
        display_name: name,
        transcript_aliases: item.speaker_label ? [item.speaker_label] : [name],
      });
      await api.assignOwner(item.commitment_id, { person_id: member.id });
      load();
      onResolved?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setAssigning(null);
    }
  };

  return (
    <section className="card">
      <div className="card-title">Pending Identity ({items.length})</div>
      {loading && <p className="empty-state">Loading…</p>}
      {error && <div className="error-banner">{error}</div>}

      {!loading && items.length === 0 && (
        <p className="empty-state">All commitments have matched owners.</p>
      )}

      {!loading && team.length === 0 && items.length > 0 && (
        <p style={{ fontSize: "0.85rem", color: "#666", marginBottom: 12 }}>
          <Link to="/team">Add your team</Link> to enable automatic speaker matching.
        </p>
      )}

      {!loading &&
        items.map((item) => (
          <div
            key={item.commitment_id}
            style={{
              padding: "0.75rem 0",
              borderBottom: "1px solid #f3f4f6",
            }}
          >
            <button
              type="button"
              onClick={() => onSelect?.(item.commitment_id)}
              style={{
                background: "none",
                border: "none",
                padding: 0,
                textAlign: "left",
                cursor: "pointer",
                fontWeight: 500,
                fontSize: "0.9rem",
              }}
            >
              {item.description}
            </button>
            <div style={{ fontSize: "0.8rem", color: "#666", margin: "4px 0 8px" }}>
              Speaker: {item.speaker_label ?? "Unknown"}
            </div>

            {team.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 8 }}>
                {team.map((member) => (
                  <button
                    key={member.id}
                    type="button"
                    className="btn btn-sm"
                    disabled={assigning === item.commitment_id}
                    onClick={() => assignOwner(item.commitment_id, member.id)}
                    style={{ justifyContent: "flex-start" }}
                  >
                    Match to {member.display_name}
                  </button>
                ))}
              </div>
            )}

            <div style={{ display: "flex", gap: 8 }}>
              <input
                className="input"
                style={{ flex: 1, fontSize: "0.85rem" }}
                placeholder="Or create new person"
                value={createForms[item.commitment_id] ?? item.speaker_label ?? ""}
                onChange={(e) =>
                  setCreateForms({ ...createForms, [item.commitment_id]: e.target.value })
                }
              />
              <button
                type="button"
                className="btn btn-sm btn-primary"
                disabled={assigning === item.commitment_id}
                onClick={() => createAndAssign(item)}
              >
                Create
              </button>
            </div>
          </div>
        ))}
    </section>
  );
}

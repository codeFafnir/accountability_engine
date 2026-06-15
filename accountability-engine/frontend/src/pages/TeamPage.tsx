import { useCallback, useEffect, useState } from "react";

import { api } from "../api/client";
import type { TeamMember, TeamMemberCreateRequest, TeamMemberUpdateRequest } from "../types";

const emptyForm: TeamMemberCreateRequest = {
  display_name: "",
  email: "",
  discord_user_id: "",
  transcript_aliases: [],
};

interface MemberCardProps {
  member: TeamMember;
  onUpdated: () => void;
  onDeleted: () => void;
}

function MemberCard({ member, onUpdated, onDeleted }: MemberCardProps): JSX.Element {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<TeamMemberUpdateRequest>({
    display_name: member.display_name,
    email: member.email ?? "",
    discord_user_id: member.discord_user_id ?? "",
    transcript_aliases: member.transcript_aliases,
  });
  const [aliasesText, setAliasesText] = useState(member.transcript_aliases.join(", "));
  const [saving, setSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  const handleSave = async (): Promise<void> => {
    setSaving(true);
    setEditError(null);
    try {
      const aliases = aliasesText
        .split(",")
        .map((p) => p.trim())
        .filter(Boolean);
      await api.updateTeamMember(member.id, {
        display_name: form.display_name?.trim() || member.display_name,
        email: (form.email as string)?.trim() || null,
        discord_user_id: (form.discord_user_id as string)?.trim() || null,
        transcript_aliases: aliases,
      });
      setEditing(false);
      onUpdated();
    } catch (err) {
      setEditError(err instanceof Error ? err.message : "Failed to save");
    } finally {
      setSaving(false);
    }
  };

  const hasDiscord = Boolean(member.discord_user_id);

  return (
    <li
      style={{
        padding: "0.75rem",
        background: "#f9fafb",
        borderRadius: 6,
        border: `1px solid ${!hasDiscord ? "#fcd34d" : "#e5e7eb"}`,
      }}
    >
      {editing ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: "0.82rem" }}>
            Display name
            <input
              className="input"
              value={form.display_name ?? ""}
              onChange={(e) => setForm({ ...form, display_name: e.target.value })}
            />
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: "0.82rem" }}>
            Email
            <input
              className="input"
              type="email"
              value={(form.email as string) ?? ""}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="jake@company.com"
            />
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: "0.82rem" }}>
            Discord User ID
            <input
              className="input"
              value={(form.discord_user_id as string) ?? ""}
              onChange={(e) => setForm({ ...form, discord_user_id: e.target.value })}
              placeholder="e.g. 100001"
            />
            <span style={{ fontSize: "0.75rem", color: "#888" }}>
              Right-click the user in Discord → Copy User ID (requires Developer Mode)
            </span>
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: 3, fontSize: "0.82rem" }}>
            Transcript labels (comma-separated)
            <input
              className="input"
              value={aliasesText}
              onChange={(e) => setAliasesText(e.target.value)}
              placeholder="Jake Smith, Jake S."
            />
          </label>
          {editError && (
            <span style={{ fontSize: "0.8rem", color: "#dc2626" }}>{editError}</span>
          )}
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              disabled={saving}
              onClick={handleSave}
            >
              {saving ? "Saving…" : "Save"}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setEditing(false)}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontWeight: 600 }}>{member.display_name}</div>
            {member.email && (
              <div style={{ fontSize: "0.8rem", color: "#666" }}>{member.email}</div>
            )}
            <div style={{ fontSize: "0.8rem", marginTop: 4 }}>
              {hasDiscord ? (
                <span style={{ color: "#059669" }}>
                  Discord: {member.discord_user_id}
                </span>
              ) : (
                <span style={{ color: "#b45309", fontWeight: 500 }}>
                  Discord: Not set — cannot send commitments
                </span>
              )}
            </div>
            {member.transcript_aliases.length > 0 && (
              <div style={{ fontSize: "0.75rem", color: "#888", marginTop: 3 }}>
                Labels: {member.transcript_aliases.join(", ")}
              </div>
            )}
          </div>
          <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setEditing(true)}
            >
              Edit
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={onDeleted}
            >
              Remove
            </button>
          </div>
        </div>
      )}
    </li>
  );
}

export function TeamPage(): JSX.Element {
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<TeamMemberCreateRequest>(emptyForm);
  const [aliasesText, setAliasesText] = useState("");
  const [saving, setSaving] = useState(false);

  const loadTeam = useCallback(() => {
    setLoading(true);
    setError(null);
    api
      .listTeam()
      .then((data) => setMembers(data.members))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadTeam();
  }, [loadTeam]);

  const handleCreate = async (event: React.FormEvent): Promise<void> => {
    event.preventDefault();
    if (!form.display_name.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const aliases = aliasesText
        .split(",")
        .map((p) => p.trim())
        .filter(Boolean);
      await api.createTeamMember({
        display_name: form.display_name.trim(),
        email: form.email?.trim() || null,
        discord_user_id: form.discord_user_id?.trim() || null,
        transcript_aliases: aliases,
      });
      setForm(emptyForm);
      setAliasesText("");
      loadTeam();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add member");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (personId: string): Promise<void> => {
    setError(null);
    try {
      await api.deleteTeamMember(personId);
      loadTeam();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove member");
    }
  };

  const missingDiscord = members.filter((m) => !m.discord_user_id);

  return (
    <div className="page">
      <div className="page-header">
        <h1>Team</h1>
        <p>
          Add your team before uploading transcripts. Discord User IDs are required to send
          commitment summaries to the Discord channel.
        </p>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="grid-2">
        <section className="card">
          <div className="card-title">Add team member</div>
          <form onSubmit={handleCreate} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.85rem" }}>
              Display name
              <input
                className="input"
                value={form.display_name}
                onChange={(e) => setForm({ ...form, display_name: e.target.value })}
                placeholder="Jake Smith"
                required
              />
            </label>
            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.85rem" }}>
              Email (optional)
              <input
                className="input"
                type="email"
                value={form.email ?? ""}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="jake@company.com"
              />
            </label>
            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.85rem" }}>
              Discord User ID (optional)
              <input
                className="input"
                value={form.discord_user_id ?? ""}
                onChange={(e) => setForm({ ...form, discord_user_id: e.target.value })}
                placeholder="e.g. 100001"
              />
              <span style={{ fontSize: "0.75rem", color: "#888" }}>
                Enable Developer Mode in Discord → right-click user → Copy User ID
              </span>
            </label>
            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.85rem" }}>
              Transcript labels (comma-separated)
              <input
                className="input"
                value={aliasesText}
                onChange={(e) => setAliasesText(e.target.value)}
                placeholder="Jake Smith, Jake S., Smith, Jake"
              />
            </label>
            <p style={{ fontSize: "0.8rem", color: "#666", margin: 0 }}>
              Use the exact names Zoom shows in VTT files. Matching improves when labels are listed here.
            </p>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving…" : "Add to team"}
            </button>
          </form>
        </section>

        <section className="card">
          <div className="card-title">Team roster ({members.length})</div>

          {!loading && missingDiscord.length > 0 && (
            <div
              style={{
                background: "#fffbeb",
                border: "1px solid #fcd34d",
                borderRadius: 6,
                padding: "0.6rem 0.75rem",
                fontSize: "0.85rem",
                color: "#92400e",
                marginBottom: 12,
              }}
            >
              <strong>{missingDiscord.length} of {members.length}</strong> member
              {missingDiscord.length !== 1 ? "s are" : " is"} missing a Discord ID — commitments
              cannot be sent until all members have one. Click <strong>Edit</strong> on each card to add it.
            </div>
          )}

          {loading && <p className="empty-state">Loading team…</p>}
          {!loading && members.length === 0 && (
            <p className="empty-state">No team members yet. Add your team before ingesting transcripts.</p>
          )}
          {!loading && members.length > 0 && (
            <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 10 }}>
              {members.map((member) => (
                <MemberCard
                  key={member.id}
                  member={member}
                  onUpdated={loadTeam}
                  onDeleted={() => handleDelete(member.id)}
                />
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

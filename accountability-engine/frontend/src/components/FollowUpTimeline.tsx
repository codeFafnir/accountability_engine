import type { FollowUpRecord } from "../types";
import { formatDate } from "../utils/status";

interface FollowUpTimelineProps {
  followUps: FollowUpRecord[];
}

export function FollowUpTimeline({ followUps }: FollowUpTimelineProps): JSX.Element {
  if (followUps.length === 0) {
    return (
      <section className="card">
        <div className="card-title">Follow-ups</div>
        <p className="empty-state">No follow-ups scheduled yet.</p>
      </section>
    );
  }

  return (
    <section className="card">
      <div className="card-title">Follow-ups</div>
      <ol style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 16 }}>
        {followUps.map((followUp, index) => (
          <li
            key={`${followUp.tone_level}-${followUp.sent_at ?? index}`}
            style={{ position: "relative", paddingLeft: 20 }}
          >
            <span
              style={{
                position: "absolute",
                left: 0,
                top: 6,
                width: 8,
                height: 8,
                borderRadius: "50%",
                background: followUp.sent_at ? "#22c55e" : "#d1d5db",
              }}
            />
            <div style={{ fontSize: "0.8rem", color: "#666", marginBottom: 4 }}>
              Level {followUp.tone_level}
              {followUp.sent_at ? ` · sent ${formatDate(followUp.sent_at)}` : " · scheduled"}
            </div>
            <p style={{ fontSize: "0.9rem", marginBottom: 8 }}>{followUp.draft_message}</p>
            {followUp.discord_replies.length > 0 && (
              <ul style={{ margin: 0, padding: "0 0 0 12px", fontSize: "0.85rem", color: "#444" }}>
                {followUp.discord_replies.map((reply, replyIndex) => (
                  <li key={`${reply.created_at}-${replyIndex}`} style={{ marginBottom: 4 }}>
                    <span style={{ color: "#666" }}>{formatDate(reply.created_at)}: </span>
                    {reply.text}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

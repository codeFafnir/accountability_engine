import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { DiscordHealthResponse } from "../types";

const REASON_HINTS: Record<string, string> = {
  no_token: "Set DISCORD_BOT_TOKEN in .env and restart the discord-bot container.",
  message_content_intent_disabled:
    "In the Discord Developer Portal → your app → Bot → Privileged Gateway Intents → enable MESSAGE CONTENT INTENT → Save, then restart discord-bot.",
  invalid_token:
    "Reset the token in the Developer Portal → Bot → Reset Token, paste it into DISCORD_BOT_TOKEN in .env, then restart discord-bot.",
  stale_heartbeat:
    "The bot process may have crashed. Check: docker compose logs discord-bot",
  no_heartbeat:
    "The bot container has not started yet or Redis is unreachable. Check: docker compose ps",
  unknown:
    "Redis may be unreachable. Check: docker compose logs redis",
};

function DiscordHealthCard(): JSX.Element {
  const [health, setHealth] = useState<DiscordHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getDiscordHealth()
      .then(setHealth)
      .catch((err: Error) => setFetchError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const ok = health?.connected === true;
  const badgeColor = loading ? "#9ca3af" : ok ? "#16a34a" : "#dc2626";
  const badgeLabel = loading ? "Checking…" : ok ? "Connected" : "Unavailable";

  const hint =
    !loading && !ok && health?.reason ? (REASON_HINTS[health.reason] ?? health.reason) : null;

  return (
    <section className="card">
      <div className="card-title" style={{ display: "flex", alignItems: "center", gap: 10 }}>
        Discord Bot
        <span
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 5,
            fontSize: "0.8rem",
            fontWeight: 600,
            color: badgeColor,
            background: `${badgeColor}18`,
            padding: "2px 8px",
            borderRadius: 12,
          }}
        >
          <span
            style={{
              width: 7,
              height: 7,
              borderRadius: "50%",
              background: badgeColor,
              display: "inline-block",
            }}
          />
          {badgeLabel}
        </span>
      </div>

      {!loading && fetchError && (
        <p style={{ fontSize: "0.85rem", color: "#dc2626" }}>Could not reach /health/discord: {fetchError}</p>
      )}

      {!loading && health && ok && (
        <p style={{ fontSize: "0.85rem", color: "#444" }}>
          Logged in as <strong>{health.bot_user ?? "unknown"}</strong>. Message Content intent is
          active — the bot can read thread replies and answer @mentions.
        </p>
      )}

      {!loading && health && !ok && hint && (
        <p style={{ fontSize: "0.85rem", color: "#666", lineHeight: 1.5 }}>{hint}</p>
      )}
    </section>
  );
}

export function SettingsPage(): JSX.Element {
  const connectUrl = api.calendarConnectUrl();

  return (
    <div className="page" style={{ maxWidth: 560 }}>
      <div className="page-header">
        <h1>Settings</h1>
        <p>Connect integrations for speaker resolution and calendar context.</p>
      </div>

      <DiscordHealthCard />

      <section className="card">
        <div className="card-title">Google Calendar</div>
        <p style={{ fontSize: "0.9rem", color: "#444", marginBottom: 16, lineHeight: 1.5 }}>
          Connect read-only calendar access to link meetings with events and provide deadline-week
          context for follow-ups.
        </p>
        <a href={connectUrl} className="btn btn-primary">
          Connect Google Calendar
        </a>
      </section>

      <section className="card">
        <div className="card-title">API Configuration</div>
        <dl style={{ margin: 0, fontSize: "0.85rem", display: "grid", gridTemplateColumns: "auto 1fr", gap: "0.5rem 1rem" }}>
          <dt style={{ color: "#666" }}>API Key</dt>
          <dd>{import.meta.env.VITE_API_KEY ? "Configured via VITE_API_KEY" : "Not set — add to .env"}</dd>
          <dt style={{ color: "#666" }}>Backend</dt>
          <dd>Proxied to localhost:8000 via /api</dd>
        </dl>
      </section>
    </div>
  );
}

import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { CalendarContext, CalendarEvent } from "../types";
import { formatDate } from "../utils/status";

interface CalendarContextPanelProps {
  personId: string;
  context?: CalendarContext | null;
}

function EventList({ events }: { events: CalendarEvent[] }): JSX.Element {
  if (events.length === 0) {
    return <p className="empty-state">No calendar events this week.</p>;
  }

  return (
    <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 8 }}>
      {events.map((event, index) => (
        <li
          key={`${event.title}-${event.starts_at}-${index}`}
          style={{
            padding: "0.5rem 0.75rem",
            background: "#f9fafb",
            borderRadius: 6,
            fontSize: "0.85rem",
          }}
        >
          <div style={{ fontWeight: 500 }}>{event.title}</div>
          <div style={{ color: "#666", fontSize: "0.8rem" }}>
            {formatDate(event.starts_at)} – {formatDate(event.ends_at)}
            {event.is_all_day && " · all day"}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function CalendarContextPanel({ personId, context }: CalendarContextPanelProps): JSX.Element {
  const [events, setEvents] = useState<CalendarEvent[]>(context?.events ?? []);
  const [openCount, setOpenCount] = useState(context?.open_commitment_count_that_week ?? 0);
  const [syncedAt, setSyncedAt] = useState<string | null>(null);
  const [loading, setLoading] = useState(!context);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (context) {
      setEvents(context.events);
      setOpenCount(context.open_commitment_count_that_week);
      return;
    }

    setLoading(true);
    api
      .getPersonCalendar(personId)
      .then((data) => {
        setEvents(data.events);
        setSyncedAt(data.synced_at);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [personId, context]);

  return (
    <section className="card">
      <div className="card-title">Calendar Context</div>
      {loading && <p className="empty-state">Loading calendar…</p>}
      {error && <div className="error-banner">{error}</div>}
      {!loading && !error && (
        <>
          <p style={{ fontSize: "0.85rem", color: "#666", marginBottom: 12 }}>
            {openCount} open commitment{openCount !== 1 ? "s" : ""} due this week
            {syncedAt && ` · synced ${formatDate(syncedAt)}`}
          </p>
          <EventList events={events} />
        </>
      )}
    </section>
  );
}

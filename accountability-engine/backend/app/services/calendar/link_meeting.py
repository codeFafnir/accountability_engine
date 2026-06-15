import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.repositories import meetings as meetings_repo
from app.models.entities import CalendarEvent, Meeting


def link_meeting_to_calendar(db: Session, meeting_id: uuid.UUID) -> uuid.UUID | None:
    meeting = meetings_repo.get_meeting(db, meeting_id)
    if meeting is None or meeting.occurred_at is None:
        return None

    window_start = meeting.occurred_at - timedelta(minutes=15)
    window_end = meeting.occurred_at + timedelta(minutes=15)

    stmt = select(CalendarEvent).where(
        CalendarEvent.starts_at <= window_end,
        CalendarEvent.ends_at >= window_start,
    )
    candidates = list(db.scalars(stmt))
    if not candidates:
        return None

    best = min(candidates, key=lambda e: abs((e.starts_at - meeting.occurred_at).total_seconds()))
    meeting.calendar_event_id = best.id
    db.flush()
    return best.id


def calendar_attendees_for_meeting(db: Session, meeting: Meeting) -> list[dict]:
    if meeting.calendar_event_id is None:
        return []
    event = db.get(CalendarEvent, meeting.calendar_event_id)
    if event is None or not event.attendee_emails:
        return []
    return [{"email": email, "display_name": email.split("@")[0]} for email in event.attendee_emails]

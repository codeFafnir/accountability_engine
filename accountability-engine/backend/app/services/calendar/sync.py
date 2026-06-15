import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.repositories import people as people_repo
from app.models.entities import CalendarEvent
from app.services.calendar.google_client import fetch_events


def sync_person_calendar(db: Session, person_id: uuid.UUID) -> dict:
    person = people_repo.get_person(db, person_id)
    if person is None:
        raise ValueError(f"Person not found: {person_id}")

    now = datetime.now(timezone.utc)
    time_min = now - timedelta(days=7)
    time_max = now + timedelta(days=30)
    events = fetch_events(person.google_refresh_token, time_min, time_max)

    synced = 0
    for event in events:
        stmt = select(CalendarEvent).where(CalendarEvent.external_id == event.external_id)
        row = db.scalar(stmt)
        if row is None:
            row = CalendarEvent(
                external_id=event.external_id,
                person_id=person_id,
                title=event.title,
                starts_at=event.starts_at,
                ends_at=event.ends_at,
                attendee_emails=event.attendee_emails,
                is_all_day=event.is_all_day,
            )
            db.add(row)
        else:
            row.title = event.title
            row.starts_at = event.starts_at
            row.ends_at = event.ends_at
            row.attendee_emails = event.attendee_emails
            row.is_all_day = event.is_all_day
            row.synced_at = datetime.now(timezone.utc)
        synced += 1

    db.commit()
    return {"person_id": str(person_id), "event_count": synced}


def sync_all_calendars(db: Session) -> dict:
    people = people_repo.list_people(db)
    total_events = 0
    synced_people = 0
    for person in people:
        if person.google_refresh_token:
            result = sync_person_calendar(db, person.id)
            total_events += result["event_count"]
            synced_people += 1
    return {"synced_people": synced_people, "event_count": total_events}

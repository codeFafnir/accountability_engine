import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.repositories import commitments as commitments_repo
from app.db.repositories import meetings as meetings_repo
from app.db.repositories import people as people_repo
from app.models.entities import CalendarEvent, CommitmentStatus


def _week_bounds(deadline_at: datetime) -> tuple[datetime, datetime]:
    dt = deadline_at if deadline_at.tzinfo else deadline_at.replace(tzinfo=timezone.utc)
    start = dt - timedelta(days=dt.weekday())
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=7)
    return start, end


def owner_calendar_context(
    db: Session,
    person_id: uuid.UUID,
    deadline_at: datetime | None,
    meeting_id: uuid.UUID | None,
) -> dict:
    person = people_repo.get_person(db, person_id)
    if person is None:
        raise ValueError(f"Person not found: {person_id}")

    events: list[dict] = []
    week_start = week_end = None
    if deadline_at:
        week_start, week_end = _week_bounds(deadline_at)
        stmt = select(CalendarEvent).where(
            CalendarEvent.person_id == person_id,
            CalendarEvent.starts_at >= week_start,
            CalendarEvent.starts_at < week_end,
        )
        for event in db.scalars(stmt):
            events.append(
                {
                    "title": event.title,
                    "starts_at": event.starts_at.isoformat(),
                    "ends_at": event.ends_at.isoformat(),
                    "is_all_day": event.is_all_day,
                }
            )

    open_count = 0
    if week_start and week_end:
        for c in commitments_repo.list_open_commitments_for_owner(db, person_id):
            if c.deadline_at and week_start <= c.deadline_at < week_end:
                open_count += 1

    linked_title = None
    if meeting_id:
        meeting = meetings_repo.get_meeting(db, meeting_id)
        if meeting and meeting.calendar_event_id:
            cal = db.get(CalendarEvent, meeting.calendar_event_id)
            if cal:
                linked_title = cal.title

    return {
        "person_id": str(person_id),
        "deadline_week": {
            "start": week_start.date().isoformat() if week_start else None,
            "end": week_end.date().isoformat() if week_end else None,
        },
        "events": events,
        "open_commitment_count_that_week": open_count,
        "linked_meeting_title": linked_title,
    }

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.repositories import people as people_repo
from app.db.session import get_db
from app.models.entities import CalendarEvent
from app.schemas.common import CalendarEventOut, PersonCalendarOut

router = APIRouter(prefix="/people", tags=["calendar"])


@router.get("/{person_id}/calendar", response_model=PersonCalendarOut)
def get_person_calendar(person_id: UUID, db: Session = Depends(get_db)) -> PersonCalendarOut:
    person = people_repo.get_person(db, person_id)
    if person is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Person not found")

    stmt = select(CalendarEvent).where(CalendarEvent.person_id == person_id)
    events = list(db.scalars(stmt))
    synced_at = max((e.synced_at for e in events), default=None)

    return PersonCalendarOut(
        person_id=person_id,
        synced_at=synced_at,
        events=[
            CalendarEventOut(
                title=e.title,
                starts_at=e.starts_at,
                ends_at=e.ends_at,
                is_all_day=e.is_all_day,
            )
            for e in events
        ],
    )

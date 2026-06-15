from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.db.repositories import people as people_repo
from app.db.session import get_db
from app.services.calendar.google_client import exchange_code, get_authorization_url

router = APIRouter(prefix="/oauth", tags=["oauth"])


@router.get("/google/start")
def google_oauth_start(person_id: UUID = Query(...)) -> dict:
    url = get_authorization_url(state=str(person_id))
    return {"authorization_url": url, "person_id": str(person_id)}


@router.get("/google/callback")
def google_oauth_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    person_id = UUID(state)
    person = people_repo.get_person(db, person_id)
    if person is None:
        raise HTTPException(status_code=404, detail="Person not found")
    refresh_token = exchange_code(code)
    people_repo.update_person_google_token(db, person_id, refresh_token)
    db.commit()
    from app.config import settings
    return RedirectResponse(url=f"{settings.frontend_url.rstrip('/')}/settings?calendar=connected")


@router.get("/google/mock")
def google_oauth_mock(
    person_id: UUID = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    if person_id:
        people_repo.update_person_google_token(db, person_id, "mock-refresh-token")
        db.commit()
    return {"status": "mock_connected", "person_id": str(person_id) if person_id else None}

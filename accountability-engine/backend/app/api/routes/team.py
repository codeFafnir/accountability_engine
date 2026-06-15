from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.repositories import people as people_repo
from app.db.session import get_db
from app.schemas.common import (
    SpeakerConfirmCreateIn,
    SpeakerConfirmOut,
    TeamListOut,
    TeamMemberCreateIn,
    TeamMemberOut,
    TeamMemberUpdateIn,
)

router = APIRouter(prefix="/team", tags=["team"])


def _to_out(person) -> TeamMemberOut:
    return TeamMemberOut(
        id=person.id,
        display_name=person.display_name,
        email=person.email,
        discord_user_id=person.discord_user_id,
        transcript_aliases=person.transcript_aliases or [],
        created_at=person.created_at,
    )


@router.get("", response_model=TeamListOut)
def list_team(db: Session = Depends(get_db)) -> TeamListOut:
    members = [_to_out(person) for person in people_repo.list_people(db)]
    return TeamListOut(members=members)


@router.post("", response_model=TeamMemberOut, status_code=status.HTTP_201_CREATED)
def create_team_member(
    body: TeamMemberCreateIn,
    db: Session = Depends(get_db),
) -> TeamMemberOut:
    aliases = [a.strip() for a in body.transcript_aliases if a.strip()]
    if body.display_name.strip() not in aliases:
        aliases.append(body.display_name.strip())

    person = people_repo.create_person(
        db,
        display_name=body.display_name.strip(),
        email=body.email,
        discord_user_id=body.discord_user_id,
        transcript_aliases=aliases,
    )
    people_repo.sync_person_transcript_aliases(db, person.id, aliases)
    db.commit()
    db.refresh(person)
    return _to_out(person)


@router.put("/{person_id}", response_model=TeamMemberOut)
def update_team_member(
    person_id: UUID,
    body: TeamMemberUpdateIn,
    db: Session = Depends(get_db),
) -> TeamMemberOut:
    person = people_repo.update_person(
        db,
        person_id,
        display_name=body.display_name.strip() if body.display_name else None,
        email=body.email,
        discord_user_id=body.discord_user_id,
        transcript_aliases=body.transcript_aliases,
    )
    if person is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found")
    if body.transcript_aliases is not None:
        aliases = [a.strip() for a in body.transcript_aliases if a.strip()]
        if person.display_name not in aliases:
            aliases.append(person.display_name)
        person.transcript_aliases = aliases
        people_repo.sync_person_transcript_aliases(db, person.id, aliases)
    db.commit()
    db.refresh(person)
    return _to_out(person)


@router.delete("/{person_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team_member(person_id: UUID, db: Session = Depends(get_db)) -> None:
    deleted = people_repo.delete_person(db, person_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found")
    db.commit()

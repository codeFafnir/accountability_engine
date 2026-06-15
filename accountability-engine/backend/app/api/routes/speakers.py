from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.repositories import people as people_repo
from app.db.session import get_db
from app.schemas.common import (
    SpeakerCandidate,
    SpeakerConfirmCreateIn,
    SpeakerConfirmIn,
    SpeakerConfirmOut,
    SpeakerStatusOut,
    SpeakersListOut,
)
from app.services.speaker_identity import _team_candidates

router = APIRouter(prefix="/meetings", tags=["speakers"])


@router.get("/{meeting_id}/speakers", response_model=SpeakersListOut)
def list_speakers(meeting_id: UUID, db: Session = Depends(get_db)) -> SpeakersListOut:
    aliases = people_repo.get_aliases_for_meeting(db, meeting_id)
    speakers: list[SpeakerStatusOut] = []
    for alias in aliases:
        needs_candidates = alias.resolution_status.value in (
            "ambiguous",
            "unresolved",
            "blocked",
        )
        candidates: list[SpeakerCandidate] = []
        if needs_candidates:
            for item in _team_candidates(db, alias.transcript_label):
                candidates.append(
                    SpeakerCandidate(
                        person_id=UUID(item["person_id"]),
                        display_name=item["display_name"],
                        email=item["email"],
                        score=item["score"],
                    )
                )
        speakers.append(
            SpeakerStatusOut(
                transcript_label=alias.transcript_label,
                resolution_status=alias.resolution_status,
                person_id=alias.person_id,
                match_confidence=alias.match_confidence,
                candidates=candidates,
            )
        )
    return SpeakersListOut(speakers=speakers)


@router.post("/{meeting_id}/speakers/confirm", response_model=SpeakerConfirmOut)
def confirm_speaker(
    meeting_id: UUID,
    body: SpeakerConfirmIn,
    db: Session = Depends(get_db),
) -> SpeakerConfirmOut:
    alias = people_repo.confirm_speaker_alias(
        db,
        meeting_id=meeting_id,
        transcript_label=body.transcript_label,
        person_id=body.person_id,
    )
    if alias is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Speaker not found")
    db.commit()
    return SpeakerConfirmOut(
        transcript_label=alias.transcript_label,
        person_id=alias.person_id,
        resolution_status=alias.resolution_status,
    )


@router.post("/{meeting_id}/speakers/confirm-create", response_model=SpeakerConfirmOut)
def confirm_speaker_create(
    meeting_id: UUID,
    body: SpeakerConfirmCreateIn,
    db: Session = Depends(get_db),
) -> SpeakerConfirmOut:
    aliases = [a.strip() for a in body.transcript_aliases if a.strip()]
    if body.transcript_label.strip() not in aliases:
        aliases.append(body.transcript_label.strip())

    person = people_repo.create_person(
        db,
        display_name=body.display_name.strip(),
        email=body.email,
        transcript_aliases=aliases,
    )
    people_repo.sync_person_transcript_aliases(db, person.id, aliases)
    alias = people_repo.confirm_speaker_alias(
        db,
        meeting_id=meeting_id,
        transcript_label=body.transcript_label.strip(),
        person_id=person.id,
    )
    if alias is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Confirm failed")
    db.commit()
    return SpeakerConfirmOut(
        transcript_label=alias.transcript_label,
        person_id=alias.person_id,
        resolution_status=alias.resolution_status,
    )

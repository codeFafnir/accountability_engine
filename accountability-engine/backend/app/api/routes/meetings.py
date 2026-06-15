import hashlib
import hmac
import time
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import require_api_key
from app.db.session import get_db
from app.db.repositories import commitments as commitments_repo
from app.db.repositories import meetings as meetings_repo
from app.db.repositories import people as people_repo
from app.db.repositories.base import log_audit_event
from app.schemas.common import IngestOut, MeetingDetailOut, MeetingListItem, MeetingOut, MeetingsListOut, SegmentOut, CommitmentSummary, SendCommitmentsOut, SpeakerSummary
from app.services.ingest import ingest_vtt
from app.services.ingest_summary import send_meeting_summary_to_discord

router = APIRouter(prefix="/meetings", tags=["meetings"])


@router.post("/ingest", response_model=IngestOut)
async def ingest_meeting(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    occurred_at: datetime | None = Form(default=None),
    db: Session = Depends(get_db),
) -> IngestOut:
    if not file.filename or not file.filename.lower().endswith(".vtt"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must be .vtt")
    raw = await file.read()
    if b"WEBVTT" not in raw[:32]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid VTT content")
    try:
        result = ingest_vtt(db, raw, title=title, occurred_at=occurred_at)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return IngestOut(**result)


@router.get("", response_model=MeetingsListOut)
def list_all_meetings(db: Session = Depends(get_db)) -> MeetingsListOut:
    meetings = meetings_repo.list_meetings(db)
    items = [
        MeetingListItem(
            id=m.id,
            title=m.title,
            occurred_at=m.occurred_at,
            source_type=m.source_type,
            commitment_count=len(commitments_repo.list_commitments_for_meeting(db, m.id)),
            discord_summary_sent_at=m.discord_summary_sent_at,
            created_at=m.created_at,
        )
        for m in meetings
    ]
    return MeetingsListOut(meetings=items)


@router.get("/{meeting_id}", response_model=MeetingDetailOut)
def get_meeting(meeting_id: UUID, db: Session = Depends(get_db)) -> MeetingDetailOut:
    meeting = meetings_repo.get_meeting(db, meeting_id)
    if meeting is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found")

    segments = meetings_repo.get_segments_for_meeting(db, meeting_id)
    commitments = commitments_repo.list_commitments_for_meeting(db, meeting_id)
    aliases = people_repo.get_aliases_for_meeting(db, meeting_id)

    return MeetingDetailOut(
        meeting=MeetingOut.model_validate(meeting),
        segments=[SegmentOut.model_validate(s) for s in segments],
        commitments=[
            CommitmentSummary(
                id=c.id,
                description=c.description,
                deadline_at=c.deadline_at,
                status=c.status,
                owner=c.owner.display_name if c.owner else None,
                meeting_id=meeting.id,
                meeting_title=meeting.title,
            )
            for c in commitments
        ],
        speakers=[
            SpeakerSummary(
                label=a.transcript_label,
                resolution_status=a.resolution_status,
                person_id=a.person_id,
            )
            for a in aliases
        ],
    )


@router.post("/{meeting_id}/send-commitments", response_model=SendCommitmentsOut)
def send_meeting_commitments(meeting_id: UUID, db: Session = Depends(get_db)) -> SendCommitmentsOut:
    meeting = meetings_repo.get_meeting(db, meeting_id)
    if meeting is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found")

    commitments = commitments_repo.list_commitments_for_meeting(db, meeting_id)
    missing = []
    for c in commitments:
        if c.owner_id is None:
            missing.append({
                "commitment_id": str(c.id),
                "reason": "no_owner",
                "description": c.description,
            })
        elif c.owner and not c.owner.discord_user_id:
            missing.append({
                "commitment_id": str(c.id),
                "reason": "no_discord_id",
                "owner_name": c.owner.display_name,
                "description": c.description,
            })
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Some teammates are not configured for Discord",
                "missing": missing,
            },
        )

    result = send_meeting_summary_to_discord(db, meeting_id)
    now = datetime.now(timezone.utc)
    if result["sent_count"] > 0 and meeting.discord_summary_sent_at is None:
        meetings_repo.mark_discord_summary_sent(db, meeting_id, now)
    log_audit_event(
        db,
        entity_type="meeting",
        entity_id=str(meeting_id),
        event_type="discord_summary_sent",
        payload=result,
    )
    db.commit()

    return SendCommitmentsOut(
        meeting_id=meeting_id,
        sent_count=result["sent_count"],
        skipped_count=result["skipped_count"],
        sent_at=now,
        channel_results=result.get("channel_results", []),
    )


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meeting_route(meeting_id: UUID, db: Session = Depends(get_db)) -> None:
    deleted = meetings_repo.delete_meeting(db, meeting_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meeting not found")
    db.commit()

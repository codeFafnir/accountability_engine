from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.repositories import commitments as commitments_repo
from app.db.repositories import meetings as meetings_repo
from app.db.repositories import people as people_repo
from app.db.session import get_db
from app.models.entities import CommitmentStatus
from app.schemas.common import (
    AssignOwnerIn,
    AuditEventOut,
    CalendarContextOut,
    CalendarEventOut,
    CitationOut,
    CommitmentAuditOut,
    CommitmentSummary,
    DuplicatePairOut,
    DuplicatesOut,
    ExtractionOut,
    FollowUpOut,
    MergeCommitmentsIn,
    MergeCommitmentsOut,
    PendingIdentityListOut,
    PendingIdentityOut,
    ResolveDisputeIn,
    StatusUpdateOut,
    UpdateCommitmentIn,
    UpdateStatusIn,
    UpdateStatusOut,
)
from app.services.calendar.context_builder import owner_calendar_context
from app.services.dedup import find_duplicate_pairs

router = APIRouter(prefix="/commitments", tags=["commitments"])


@router.get("/pending-identity", response_model=PendingIdentityListOut)
def list_pending_identity(db: Session = Depends(get_db)) -> PendingIdentityListOut:
    items = []
    for commitment in commitments_repo.list_commitments(db):
        if commitment.status != CommitmentStatus.pending_identity:
            continue
        speaker_label = None
        if commitment.citations:
            speaker_label = commitment.citations[0].speaker_label
        items.append(
            PendingIdentityOut(
                commitment_id=commitment.id,
                meeting_id=commitment.meeting_id,
                description=commitment.description,
                speaker_label=speaker_label,
                deadline_at=commitment.deadline_at,
            )
        )
    return PendingIdentityListOut(items=items)


@router.post("/{commitment_id}/assign-owner")
def assign_owner(
    commitment_id: UUID,
    body: AssignOwnerIn,
    db: Session = Depends(get_db),
) -> dict:
    commitment = commitments_repo.get_commitment(db, commitment_id)
    if commitment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found")
    if commitment.status != CommitmentStatus.pending_identity:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Commitment is not pending identity")

    speaker_label = commitment.citations[0].speaker_label if commitment.citations else None
    if speaker_label:
        people_repo.confirm_speaker_alias(
            db,
            meeting_id=commitment.meeting_id,
            transcript_label=speaker_label,
            person_id=body.person_id,
        )
    else:
        commitment.owner_id = body.person_id
        commitment.status = CommitmentStatus.open
        db.flush()

    db.commit()
    return {
        "commitment_id": str(commitment_id),
        "person_id": str(body.person_id),
        "status": CommitmentStatus.open.value,
    }


@router.get("/{commitment_id}/audit", response_model=CommitmentAuditOut)
def get_commitment_audit(commitment_id: UUID, db: Session = Depends(get_db)) -> CommitmentAuditOut:
    commitment = commitments_repo.get_commitment(db, commitment_id)
    if commitment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found")

    citation = commitment.citations[0] if commitment.citations else None
    segment_index = None
    if citation and citation.segment_id:
        for seg in meetings_repo.get_segments_for_meeting(db, commitment.meeting_id):
            if seg.id == citation.segment_id:
                segment_index = seg.segment_index
                break

    calendar_ctx = {"events": [], "open_commitment_count_that_week": 0}
    if commitment.owner_id and commitment.deadline_at:
        calendar_ctx = owner_calendar_context(
            db,
            commitment.owner_id,
            commitment.deadline_at,
            commitment.meeting_id,
        )

    audit_events = commitments_repo.list_audit_events_for_entity(
        db, "commitment", str(commitment_id)
    )
    status_updates = commitments_repo.list_status_updates(db, commitment_id)

    meeting = meetings_repo.get_meeting(db, commitment.meeting_id)
    return CommitmentAuditOut(
        commitment=CommitmentSummary(
            id=commitment.id,
            description=commitment.description,
            deadline_at=commitment.deadline_at,
            status=commitment.status,
            owner=commitment.owner.display_name if commitment.owner else None,
            meeting_id=commitment.meeting_id,
            meeting_title=meeting.title if meeting else None,
        ),
        citation=CitationOut(
            excerpt=citation.excerpt,
            speaker_label=citation.speaker_label,
            segment_index=segment_index,
        )
        if citation
        else None,
        extraction=ExtractionOut(
            confidence=commitment.extraction_confidence,
            gemini_request_id=commitment.gemini_request_id,
            model=commitment.gemini_model,
        ),
        calendar_context=CalendarContextOut(
            events=[
                CalendarEventOut(
                    title=e["title"],
                    starts_at=datetime.fromisoformat(e["starts_at"]),
                    ends_at=datetime.fromisoformat(e["ends_at"]),
                    is_all_day=e["is_all_day"],
                )
                for e in calendar_ctx.get("events", [])
            ],
            open_commitment_count_that_week=calendar_ctx.get("open_commitment_count_that_week", 0),
        ),
        follow_ups=[
            FollowUpOut(
                tone_level=f.tone_level,
                draft_message=f.draft_message,
                sent_at=f.sent_at,
                discord_replies=[],
            )
            for f in commitment.follow_ups
        ],
        status_updates=[
            StatusUpdateOut(
                previous_status=u.previous_status,
                new_status=u.new_status,
                note=u.note,
                created_at=u.created_at,
            )
            for u in status_updates
        ],
        audit_events=[
            AuditEventOut(
                event_type=e.event_type,
                payload=e.payload,
                created_at=e.created_at,
            )
            for e in audit_events
        ],
    )


@router.patch("/{commitment_id}/status", response_model=UpdateStatusOut)
def update_commitment_status(
    commitment_id: UUID,
    body: UpdateStatusIn,
    db: Session = Depends(get_db),
) -> UpdateStatusOut:
    commitment = commitments_repo.get_commitment(db, commitment_id)
    if commitment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found")

    previous = commitment.status
    commitments_repo.update_commitment_status(db, commitment_id, status=body.status)
    commitments_repo.create_status_update(
        db,
        commitment_id=commitment_id,
        previous_status=previous,
        new_status=body.status,
        note=body.note,
    )
    db.commit()
    return UpdateStatusOut(
        commitment_id=commitment_id,
        previous_status=previous,
        new_status=body.status,
        note=body.note,
    )


@router.patch("/{commitment_id}", response_model=CommitmentSummary)
def update_commitment(
    commitment_id: UUID,
    body: UpdateCommitmentIn,
    db: Session = Depends(get_db),
) -> CommitmentSummary:
    commitment = commitments_repo.get_commitment(db, commitment_id)
    if commitment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found")

    updated = commitments_repo.update_commitment_fields(
        db,
        commitment_id,
        description=body.description,
        deadline_at=body.deadline_at,
    )
    db.commit()
    return CommitmentSummary(
        id=updated.id,
        description=updated.description,
        deadline_at=updated.deadline_at,
        status=updated.status,
        owner=updated.owner.display_name if updated.owner else None,
    )


@router.get("/check-duplicates", response_model=DuplicatesOut)
def check_duplicates(db: Session = Depends(get_db)) -> DuplicatesOut:
    from app.models.entities import Commitment as CommitmentModel

    all_commitments = commitments_repo.list_commitments(db)
    pairs = find_duplicate_pairs(all_commitments)
    meeting_cache: dict = {}

    def to_summary(c: CommitmentModel) -> CommitmentSummary:
        if c.meeting_id not in meeting_cache:
            meeting = meetings_repo.get_meeting(db, c.meeting_id)
            meeting_cache[c.meeting_id] = meeting.title if meeting else None
        return CommitmentSummary(
            id=c.id,
            description=c.description,
            deadline_at=c.deadline_at,
            status=c.status,
            owner=c.owner.display_name if c.owner else None,
            meeting_id=c.meeting_id,
            meeting_title=meeting_cache[c.meeting_id],
        )

    return DuplicatesOut(
        pairs=[DuplicatePairOut(commitment_a=to_summary(a), commitment_b=to_summary(b)) for a, b in pairs]
    )


@router.post("/merge", response_model=MergeCommitmentsOut)
def merge_commitments(body: MergeCommitmentsIn, db: Session = Depends(get_db)) -> MergeCommitmentsOut:
    canonical = commitments_repo.get_commitment(db, body.canonical_id)
    duplicate = commitments_repo.get_commitment(db, body.duplicate_id)
    if canonical is None or duplicate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found")

    co_owner_id = duplicate.owner_id
    if co_owner_id is not None:
        commitments_repo.add_co_owner(db, canonical.id, co_owner_id)
    if canonical.owner_id is not None:
        commitments_repo.add_co_owner(db, canonical.id, canonical.owner_id)

    from app.db.repositories.base import log_audit_event
    log_audit_event(
        db,
        entity_type="commitment",
        entity_id=str(canonical.id),
        event_type="commitment_merged",
        payload={"merged_commitment_id": str(duplicate.id), "co_owner_id": str(co_owner_id) if co_owner_id else None},
    )
    db.commit()
    return MergeCommitmentsOut(canonical_id=canonical.id, merged_id=duplicate.id, co_owner_id=co_owner_id)


@router.post("/{commitment_id}/resolve-dispute")
def resolve_dispute(
    commitment_id: UUID,
    body: ResolveDisputeIn,
    db: Session = Depends(get_db),
) -> dict:
    commitment = commitments_repo.get_commitment(db, commitment_id)
    if commitment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found")

    new_status = body.new_status or CommitmentStatus.open
    commitments_repo.update_commitment_status(
        db,
        commitment_id,
        status=new_status,
        disputed=False,
    )
    db.commit()
    return {"commitment_id": str(commitment_id), "status": new_status.value, "resolution": body.resolution}

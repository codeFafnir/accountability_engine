from sqlalchemy import select

from app.db.repositories import commitments as commitments_repo
from app.db.repositories import meetings as meetings_repo
from app.db.repositories import people as people_repo
from app.models.entities import Commitment, CommitmentStatus, SpeakerAlias


def test_delete_person_clears_speaker_aliases(db_session):
    person = people_repo.create_person(
        db_session,
        display_name="Temp User",
        transcript_aliases=["Temp User"],
    )
    people_repo.upsert_global_alias(db_session, "Temp User", person.id)
    db_session.flush()

    deleted = people_repo.delete_person(db_session, person.id)
    db_session.commit()

    assert deleted is True
    remaining = db_session.scalar(
        select(SpeakerAlias).where(SpeakerAlias.person_id == person.id)
    )
    assert remaining is None


def test_delete_person_unassigns_commitments(db_session):
    person = people_repo.create_person(db_session, display_name="Owner")
    meeting = meetings_repo.create_meeting(
        db_session,
        title="Delete test",
        occurred_at=None,
        source_type="zoom_vtt",
        raw_vtt_path=None,
    )
    commitment = commitments_repo.create_commitment(
        db_session,
        meeting_id=meeting.id,
        description="Task",
        owner_id=person.id,
        deadline_at=None,
        status=CommitmentStatus.open,
        escalation_level=1,
        informal_filtered=False,
        extraction_confidence=None,
        gemini_request_id=None,
        gemini_model=None,
    )
    db_session.flush()

    people_repo.delete_person(db_session, person.id)
    db_session.commit()
    db_session.refresh(commitment)

    assert commitment.owner_id is None
    assert commitment.status == CommitmentStatus.pending_identity

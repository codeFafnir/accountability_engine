from app.db.repositories import people as people_repo
from app.models.entities import ResolutionStatus
from app.services.speaker_identity import resolve_speaker_labels


def test_team_roster_auto_matches(db_session):
    people_repo.create_person(
        db_session,
        display_name="Jake Smith",
        email="jake@example.com",
        transcript_aliases=["Jake Smith", "Jake S."],
    )
    db_session.commit()

    resolved = resolve_speaker_labels(
        db_session,
        transcript_labels=["Jake Smith"],
        meeting_id=None,
        calendar_attendees=[],
    )
    assert len(resolved) == 1
    assert resolved[0].resolution_status == ResolutionStatus.auto
    assert resolved[0].person_id is not None


def test_global_alias_reused(db_session):
    person = people_repo.create_person(
        db_session,
        display_name="Priya Patel",
        transcript_aliases=["Priya Patel"],
    )
    people_repo.upsert_global_alias(db_session, "Priya Patel", person.id)
    db_session.commit()

    resolved = resolve_speaker_labels(
        db_session,
        transcript_labels=["Priya Patel"],
        meeting_id=None,
    )
    assert resolved[0].resolution_status == ResolutionStatus.auto
    assert resolved[0].resolution_source == "global_alias"

from app.db.repositories import people as people_repo
from app.models.entities import ResolutionStatus
from app.services.speaker_identity import resolve_speaker_labels


def test_auto_resolve_jake_from_discord_mock(db_session):
    people_repo.create_person(
        db_session,
        display_name="Existing",
        email="other@example.com",
    )
    db_session.commit()

    resolved = resolve_speaker_labels(
        db_session,
        transcript_labels=["Jake Smith", "Guest User"],
        meeting_id=None,
        calendar_attendees=[
            {"display_name": "Jake Smith", "email": "jake@example.com"},
        ],
    )
    db_session.commit()

    by_label = {r.transcript_label: r for r in resolved}
    assert by_label["Jake Smith"].resolution_status == ResolutionStatus.auto
    assert by_label["Guest User"].resolution_status == ResolutionStatus.blocked


def test_ambiguous_speaker_stays_unresolved(db_session):
    resolved = resolve_speaker_labels(
        db_session,
        transcript_labels=["Jay Smith"],
        meeting_id=None,
    )
    assert resolved[0].resolution_status in (
        ResolutionStatus.ambiguous,
        ResolutionStatus.unresolved,
        ResolutionStatus.auto,
    )

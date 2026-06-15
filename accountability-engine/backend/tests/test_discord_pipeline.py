from unittest.mock import patch

from app.db.repositories import commitments as commitments_repo
from app.db.repositories import meetings as meetings_repo
from app.db.repositories import people as people_repo
from app.models.entities import CommitmentStatus, ResolutionStatus
from app.services.discord_client import DiscordSendResult
from app.workers.tasks import _alias_for_owner, send_ingest_summary


def test_alias_for_owner_falls_back_to_global_alias(db_session):
    meeting = meetings_repo.create_meeting(
        db_session,
        title="Alias test",
        occurred_at=None,
        source_type="zoom_vtt",
        raw_vtt_path=None,
    )
    person = people_repo.create_person(
        db_session,
        display_name="Jake Smith",
        discord_user_id="123456789",
    )
    meetings_repo.create_segments(
        db_session,
        meeting.id,
        [{
            "speaker_label": "Jake Smith",
            "text": "I will ship it",
            "segment_index": 0,
            "start_ms": 0,
            "end_ms": 1000,
        }],
    )
    people_repo.upsert_global_alias(
        db_session,
        "Jake Smith",
        person.id,
        resolution_source="team_roster",
    )
    db_session.flush()

    alias = _alias_for_owner(db_session, meeting.id, person.id)

    assert alias is not None
    assert alias.person_id == person.id
    assert alias.resolution_status in (ResolutionStatus.auto, ResolutionStatus.confirmed)


@patch("app.services.ingest_summary.send_channel_follow_up")
@patch("app.workers.tasks._db_session")
def test_send_ingest_summary_skips_alias_gate(mock_db_session, mock_send, db_session):
    mock_db_session.return_value = db_session
    meeting = meetings_repo.create_meeting(
        db_session,
        title="Summary test",
        occurred_at=None,
        source_type="zoom_vtt",
        raw_vtt_path=None,
    )
    person = people_repo.create_person(
        db_session,
        display_name="Priya Patel",
        discord_user_id="987654321",
    )
    commitments_repo.create_commitment(
        db_session,
        meeting_id=meeting.id,
        description="Update checklist",
        owner_id=person.id,
        deadline_at=None,
        status=CommitmentStatus.open,
        escalation_level=1,
        informal_filtered=False,
        extraction_confidence=None,
        gemini_request_id=None,
        gemini_model=None,
    )
    db_session.commit()

    mock_send.return_value = DiscordSendResult(
        ok=True,
        channel_id="chan",
        message_id="msg",
        thread_id="thread",
        mock=False,
    )

    result = send_ingest_summary(str(meeting.id))

    assert result["sent_count"] == 1
    assert result["skipped_count"] == 0
    mock_send.assert_called_once()


@patch("app.services.ingest_summary.send_channel_follow_up")
def test_per_channel_dedup_skips_second_send(mock_send, db_session):
    from app.services.discord_client import DiscordSendResult as _DSR
    from app.services.ingest_summary import send_meeting_summary_to_discord

    meeting = meetings_repo.create_meeting(
        db_session,
        title="Dedup test",
        occurred_at=None,
        source_type="zoom_vtt",
        raw_vtt_path=None,
    )
    person = people_repo.create_person(
        db_session,
        display_name="Priya Patel",
        discord_user_id="987654321",
    )
    commitments_repo.create_commitment(
        db_session,
        meeting_id=meeting.id,
        description="Update checklist",
        owner_id=person.id,
        deadline_at=None,
        status=CommitmentStatus.open,
        escalation_level=1,
        informal_filtered=False,
        extraction_confidence=None,
        gemini_request_id=None,
        gemini_model=None,
    )
    db_session.commit()

    mock_send.return_value = _DSR(
        ok=True,
        channel_id="chan-1",
        message_id="msg-1",
        thread_id="thread-1",
        mock=False,
    )

    first = send_meeting_summary_to_discord(db_session, meeting.id)
    db_session.commit()
    second = send_meeting_summary_to_discord(db_session, meeting.id)

    assert first["sent_count"] == 1
    assert first["skipped_count"] == 0
    assert second["sent_count"] == 0
    assert second["skipped_count"] == 1
    assert second["channel_results"][0]["reason"] == "already_sent_to_channel"
    assert second["channel_results"][0]["message_id"] == "msg-1"
    assert mock_send.call_count == 1

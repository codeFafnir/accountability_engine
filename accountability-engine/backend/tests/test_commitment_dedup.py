from datetime import datetime, timezone
from uuid import uuid4

from app.models.entities import Commitment, CommitmentStatus, Meeting
from app.services.commitment_graph import dedupe_commitments, dedupe_extracted_items
from app.services.ingest_summary import format_person_summary, group_commitments_by_owner, severity_label


def test_dedupe_extracted_items_keeps_earlier_deadline():
    extracted = [
        {
            "description": "Ship the dashboard",
            "owner": {"speaker_label": "Jake Smith"},
            "deadline": {"date": "May 30, 2026"},
        },
        {
            "description": "ship the dashboard",
            "owner": {"speaker_label": "Jake Smith"},
            "deadline": {"date": "May 27, 2026"},
        },
    ]

    deduped = dedupe_extracted_items(extracted)

    assert len(deduped) == 1
    assert deduped[0]["deadline"]["date"] == "May 27, 2026"


def test_dedupe_commitments_keeps_earlier_deadline_and_status():
    owner_id = uuid4()
    meeting_id = uuid4()
    existing = Commitment(
        id=uuid4(),
        meeting_id=meeting_id,
        owner_id=owner_id,
        description="Update checklist",
        deadline_at=datetime(2026, 5, 30, tzinfo=timezone.utc),
        status=CommitmentStatus.open,
        escalation_level=1,
        informal_filtered=False,
    )
    candidate = Commitment(
        id=uuid4(),
        meeting_id=meeting_id,
        owner_id=owner_id,
        description="update checklist",
        deadline_at=datetime(2026, 5, 27, tzinfo=timezone.utc),
        status=CommitmentStatus.overdue,
        escalation_level=3,
        informal_filtered=False,
    )

    deduped = dedupe_commitments([existing, candidate])

    assert len(deduped) == 1
    assert deduped[0].deadline_at == datetime(2026, 5, 27, tzinfo=timezone.utc)
    assert deduped[0].status == CommitmentStatus.overdue


def test_dedupe_commitments_merges_punctuation_variants():
    owner_id = uuid4()
    meeting_id = uuid4()
    commitments = [
        Commitment(
            id=uuid4(),
            meeting_id=meeting_id,
            owner_id=owner_id,
            description="Deliver the API spec to the team.",
            deadline_at=datetime(2026, 5, 22, tzinfo=timezone.utc),
            status=CommitmentStatus.open,
            escalation_level=1,
            informal_filtered=False,
        ),
        Commitment(
            id=uuid4(),
            meeting_id=meeting_id,
            owner_id=owner_id,
            description="deliver the API spec to the team",
            deadline_at=datetime(2025, 5, 22, tzinfo=timezone.utc),
            status=CommitmentStatus.open,
            escalation_level=1,
            informal_filtered=False,
        ),
    ]

    deduped = dedupe_commitments(commitments)

    assert len(deduped) == 1
    assert deduped[0].deadline_at == datetime(2025, 5, 22, tzinfo=timezone.utc)


def test_dedupe_extracted_items_merges_punctuation_variants():
    extracted = [
        {
            "description": "Update the deployment checklist.",
            "owner": {"speaker_label": "Jake Smith"},
            "deadline": {"date": "May 29, 2026"},
        },
        {
            "description": "update the deployment checklist",
            "owner": {"speaker_label": "Jake Smith"},
            "deadline": {"date": "May 29, 2026"},
        },
    ]

    deduped = dedupe_extracted_items(extracted)

    assert len(deduped) == 1


def test_format_person_summary_includes_severity():
    owner_id = uuid4()
    meeting_id = uuid4()
    now = datetime(2026, 5, 25, tzinfo=timezone.utc)
    commitments = [
        Commitment(
            id=uuid4(),
            meeting_id=meeting_id,
            owner_id=owner_id,
            description="Publish metrics report",
            deadline_at=datetime(2026, 5, 25, tzinfo=timezone.utc),
            status=CommitmentStatus.due_today,
            escalation_level=2,
            informal_filtered=False,
        )
    ]
    meeting = Meeting(
        id=meeting_id,
        title="Weekly sync",
        occurred_at=datetime(2026, 5, 24, tzinfo=timezone.utc),
    )

    message = format_person_summary(meeting, commitments, now)

    assert "Publish metrics report" in message
    assert "Severity: Medium" in message
    assert "Total: 1 task" in message


def test_group_commitments_by_owner_deduplicates_within_owner():
    owner_id = uuid4()
    meeting_id = uuid4()
    commitments = [
        Commitment(
            id=uuid4(),
            meeting_id=meeting_id,
            owner_id=owner_id,
            description="Ship dashboard",
            deadline_at=datetime(2026, 5, 30, tzinfo=timezone.utc),
            status=CommitmentStatus.open,
            escalation_level=1,
            informal_filtered=False,
        ),
        Commitment(
            id=uuid4(),
            meeting_id=meeting_id,
            owner_id=owner_id,
            description="ship dashboard",
            deadline_at=datetime(2026, 5, 27, tzinfo=timezone.utc),
            status=CommitmentStatus.approaching,
            escalation_level=2,
            informal_filtered=False,
        ),
    ]

    grouped = group_commitments_by_owner(commitments)

    assert len(grouped[owner_id]) == 1
    assert grouped[owner_id][0].deadline_at == datetime(2026, 5, 27, tzinfo=timezone.utc)


def test_severity_label_mapping():
    assert severity_label(1) == "Low"
    assert severity_label(4) == "Critical"

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.config import settings
from app.services.ingest_summary import format_person_summary


def _commitment(description: str, deadline_at: datetime | None):
    return SimpleNamespace(description=description, deadline_at=deadline_at)


def test_format_includes_title_date_and_url():
    meeting = SimpleNamespace(
        id=uuid4(),
        title="Weekly Sync",
        occurred_at=datetime(2026, 5, 27, tzinfo=timezone.utc),
    )
    commitments = [
        _commitment("Ship API spec", datetime(2026, 5, 30, tzinfo=timezone.utc))
    ]

    msg = format_person_summary(
        meeting, commitments, datetime(2026, 5, 27, tzinfo=timezone.utc)
    )

    assert "Weekly Sync" in msg
    assert "May 27, 2026" in msg
    assert f"{settings.frontend_url}/meetings/{meeting.id}" in msg
    assert "Ship API spec" in msg
    assert "Total: 1 task" in msg


def test_format_handles_missing_date():
    meeting = SimpleNamespace(id=uuid4(), title="Ad-hoc", occurred_at=None)

    msg = format_person_summary(
        meeting,
        [_commitment("Do thing", None)],
        datetime.now(timezone.utc),
    )

    assert "date unknown" in msg
    assert "Ad-hoc" in msg

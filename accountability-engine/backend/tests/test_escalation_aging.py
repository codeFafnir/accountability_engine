"""Tests for deadline-driven escalation aging (Plan 2 fix)."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from app.models.entities import CommitmentStatus
from app.services.guardrails.escalation import compute_status_from_deadline


# ---------------------------------------------------------------------------
# compute_status_from_deadline unit tests
# ---------------------------------------------------------------------------

NOW = datetime(2026, 6, 9, 12, 0, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "days_from_now, expected_status, expected_escalation",
    [
        (-5, CommitmentStatus.on_track, 1),     # 5 days away — on track
        (-2, CommitmentStatus.approaching, 1),  # 2 days away — approaching
        (-1, CommitmentStatus.approaching, 1),  # tomorrow — approaching
        (0, CommitmentStatus.due_today, 2),     # today — due
        (1, CommitmentStatus.overdue, 3),       # 1 day overdue
        (4, CommitmentStatus.overdue, 3),       # 4 days overdue
        (5, CommitmentStatus.overdue, 4),       # 5+ days overdue — critical
    ],
)
def test_compute_status_from_deadline(days_from_now, expected_status, expected_escalation):
    deadline = NOW + timedelta(days=days_from_now)
    status, escalation = compute_status_from_deadline(deadline, as_of=NOW)
    assert status == expected_status
    assert escalation == expected_escalation


def test_no_deadline_returns_open():
    status, escalation = compute_status_from_deadline(None, as_of=NOW)
    assert status == CommitmentStatus.open
    assert escalation == 1


# ---------------------------------------------------------------------------
# refresh_commitment_statuses task: skips protected statuses
# ---------------------------------------------------------------------------

def _mock_commitment(status, deadline_days_from_now, disputed=False):
    c = MagicMock()
    c.id = uuid.uuid4()
    c.status = status
    c.disputed = disputed
    c.escalation_level = 1
    if deadline_days_from_now is not None:
        c.deadline_at = NOW + timedelta(days=deadline_days_from_now)
    else:
        c.deadline_at = None
    return c


def test_refresh_does_not_touch_completed():
    commitment = _mock_commitment(CommitmentStatus.completed, -3)
    with patch("app.workers.tasks._db_session") as mock_db, \
         patch("app.workers.tasks.commitments_repo.list_active_commitments", return_value=[commitment]):
        mock_db.return_value.__enter__ = lambda s: s
        mock_db.return_value.__exit__ = MagicMock(return_value=False)
        from app.workers.tasks import refresh_commitment_statuses
        result = refresh_commitment_statuses()
    # completed is not in list_active_commitments but even if it were, it should be skipped
    assert result["updated"] == 0 or result["total"] == 0


def test_refresh_does_not_touch_disputed():
    commitment = _mock_commitment(CommitmentStatus.open, -3, disputed=True)

    db = MagicMock()
    db.close = MagicMock()

    with patch("app.workers.tasks._db_session", return_value=db), \
         patch("app.workers.tasks.commitments_repo.list_active_commitments", return_value=[commitment]), \
         patch("app.workers.tasks.commitments_repo.create_status_update") as mock_update:
        from app.workers.tasks import refresh_commitment_statuses
        result = refresh_commitment_statuses()

    mock_update.assert_not_called()
    assert result["skipped"] == 1


def test_refresh_ages_open_to_overdue():
    commitment = _mock_commitment(CommitmentStatus.open, -3)  # 3 days overdue

    db = MagicMock()
    db.commit = MagicMock()
    db.close = MagicMock()

    created_status_updates = []

    def capture_status_update(**kwargs):
        created_status_updates.append(kwargs)

    with patch("app.workers.tasks._db_session", return_value=db), \
         patch("app.workers.tasks.commitments_repo.list_active_commitments", return_value=[commitment]), \
         patch("app.workers.tasks.commitments_repo.create_status_update", side_effect=capture_status_update), \
         patch("app.workers.tasks.datetime") as mock_dt:
        mock_dt.now.return_value = NOW
        mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
        from app.workers.tasks import refresh_commitment_statuses
        result = refresh_commitment_statuses()

    assert commitment.status == CommitmentStatus.overdue
    assert commitment.escalation_level >= 3
    assert result["updated"] == 1


def test_refresh_no_change_when_already_correct():
    # on_track commitment with deadline 10 days away — status should stay on_track
    commitment = _mock_commitment(CommitmentStatus.on_track, 10)

    db = MagicMock()
    db.commit = MagicMock()
    db.close = MagicMock()

    with patch("app.workers.tasks._db_session", return_value=db), \
         patch("app.workers.tasks.commitments_repo.list_active_commitments", return_value=[commitment]), \
         patch("app.workers.tasks.commitments_repo.create_status_update") as mock_update, \
         patch("app.workers.tasks.datetime") as mock_dt:
        mock_dt.now.return_value = NOW
        mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)
        from app.workers.tasks import refresh_commitment_statuses
        refresh_commitment_statuses()

    # on_track 10 days out stays on_track; no status_update row needed
    assert commitment.status == CommitmentStatus.on_track

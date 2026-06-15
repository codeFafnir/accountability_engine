from pathlib import Path

import pytest

from app.services.ingest import ingest_vtt
from app.models.entities import CommitmentStatus
from app.db.repositories import commitments as commitments_repo

FIXTURE = Path(__file__).parent / "fixtures" / "e2e_demo_meeting.vtt"


def test_e2e_demo_meeting_ingest(db_session):
    raw = FIXTURE.read_bytes()
    result = ingest_vtt(db_session, raw, title="E2E Demo")
    assert result["segment_count"] == 15
    assert result["commitment_count"] >= 6
    assert result["pending_identity_count"] >= 1
    blocked = [s for s in result["unresolved_speakers"] if s["status"] == "blocked"]
    assert len(blocked) >= 2
    commitments = commitments_repo.list_commitments_for_meeting(db_session, result["meeting_id"])
    open_count = sum(1 for c in commitments if c.status == CommitmentStatus.open)
    pending = sum(1 for c in commitments if c.status == CommitmentStatus.pending_identity)
    assert open_count >= 4
    assert pending >= 1

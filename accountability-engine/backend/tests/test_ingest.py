from pathlib import Path

from app.services.ingest import ingest_vtt


FIXTURES = Path(__file__).parent / "fixtures"


def test_ingest_creates_meeting_and_commitment(db_session):
    raw = (FIXTURES / "sample.vtt").read_bytes()
    result = ingest_vtt(db_session, raw, title="Sprint planning")
    assert result["segment_count"] == 4
    assert result["commitment_count"] >= 1
    assert "Jake Smith" in result["speaker_labels"]
    assert any(s["label"] == "Guest User" for s in result["unresolved_speakers"])

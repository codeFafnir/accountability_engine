from pathlib import Path

from app.services.ingest import ingest_vtt
from app.services.rag import indexer


FIXTURES = Path(__file__).parent / "fixtures"


def test_index_meeting(db_session):
    raw = (FIXTURES / "sample.vtt").read_bytes()
    result = ingest_vtt(db_session, raw, title="RAG test")
    assert result["segment_count"] > 0
    index_result = indexer.index_meeting(db_session, result["meeting_id"])
    assert index_result["chunks_indexed"] >= result["segment_count"]
    assert index_result["corpus"] == "transcripts"

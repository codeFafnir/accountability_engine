from pathlib import Path

from app.services.ingest import ingest_vtt
from app.services.rag import indexer, retriever


FIXTURES = Path(__file__).parent / "fixtures"


def test_search_finds_api_spec_line(db_session):
    raw = (FIXTURES / "sample.vtt").read_bytes()
    result = ingest_vtt(db_session, raw, title="Search test")
    indexer.reindex_corpus(db_session, "transcripts")

    hits = retriever.search(
        query="API spec Friday",
        corpus="transcripts",
        top_k=3,
        filters={"meeting_id": str(result["meeting_id"])},
    )
    assert hits
    assert any("API spec" in h["text"] for h in hits)

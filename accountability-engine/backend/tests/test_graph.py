from pathlib import Path

from app.services.commitment_graph import build_graph_json
from app.services.ingest import ingest_vtt


FIXTURES = Path(__file__).parent / "fixtures"


def test_graph_contains_commitment_nodes(db_session):
    raw = (FIXTURES / "sample.vtt").read_bytes()
    ingest_vtt(db_session, raw, title="Graph test")
    graph = build_graph_json(db_session)
    commitment_nodes = [n for n in graph["nodes"] if n["type"] == "commitment"]
    assert commitment_nodes
    assert graph["edges"]

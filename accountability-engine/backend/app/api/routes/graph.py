from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import GraphEdge, GraphEdgeType, GraphNode, GraphNodeType, GraphOut
from app.services.commitment_graph import build_graph_json

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("", response_model=GraphOut)
def get_graph(db: Session = Depends(get_db)) -> GraphOut:
    data = build_graph_json(db)
    nodes = [
        GraphNode(
            id=n["id"],
            type=GraphNodeType(n["type"]),
            label=n["label"],
            status=n.get("status"),
            deadline_at=n.get("deadline_at"),
            meeting_id=n.get("meeting_id"),
            meeting_title=n.get("meeting_title"),
        )
        for n in data["nodes"]
    ]
    edges = [
        GraphEdge(
            id=e["id"],
            source=e["source"],
            target=e["target"],
            type=GraphEdgeType(e["type"]),
        )
        for e in data["edges"]
    ]
    return GraphOut(nodes=nodes, edges=edges)

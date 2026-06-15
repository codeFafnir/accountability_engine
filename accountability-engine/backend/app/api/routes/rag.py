from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.repositories import rag as rag_repo
from app.db.session import get_db
from app.schemas.common import (
    RagIndexCommitmentOut,
    RagIndexMeetingOut,
    RagIndexStatus,
    RagReindexIn,
    RagReindexOut,
    RagResultMetadata,
    RagSearchIn,
    RagSearchOut,
    RagSearchResult,
    RagStatusOut,
)
from app.services.rag import indexer, retriever

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/index/meeting/{meeting_id}", response_model=RagIndexMeetingOut)
def index_meeting_route(meeting_id: UUID, db: Session = Depends(get_db)) -> RagIndexMeetingOut:
    result = indexer.index_meeting(db, meeting_id)
    return RagIndexMeetingOut(**result)


@router.post("/index/commitment/{commitment_id}", response_model=RagIndexCommitmentOut)
def index_commitment_route(
    commitment_id: UUID,
    db: Session = Depends(get_db),
) -> RagIndexCommitmentOut:
    result = indexer.index_commitment(db, commitment_id)
    return RagIndexCommitmentOut(**result)


@router.post("/search", response_model=RagSearchOut)
def search_rag(body: RagSearchIn) -> RagSearchOut:
    hits = retriever.search(
        query=body.query,
        corpus=body.corpus.value,
        top_k=body.top_k,
        filters=body.filters.model_dump(exclude_none=True),
    )
    results = []
    for hit in hits:
        meta = hit["metadata"]
        results.append(
            RagSearchResult(
                score=hit["score"],
                text=hit["text"],
                metadata=RagResultMetadata(
                    corpus=meta.get("corpus", ""),
                    meeting_id=meta.get("meeting_id"),
                    segment_index=meta.get("segment_index"),
                    speaker_label=meta.get("speaker_label"),
                    start_ms=meta.get("start_ms"),
                    end_ms=meta.get("end_ms"),
                    commitment_id=meta.get("commitment_id"),
                    owner_id=meta.get("owner_id"),
                    status=meta.get("status"),
                    deadline_at=meta.get("deadline_at"),
                ),
            )
        )
    return RagSearchOut(query=body.query, results=results)


@router.get("/status", response_model=RagStatusOut)
def rag_status(db: Session = Depends(get_db)) -> RagStatusOut:
    states = rag_repo.list_index_states(db)
    return RagStatusOut(
        indexes=[
            RagIndexStatus(
                corpus=s.corpus,
                path=s.index_path,
                chunk_count=s.chunk_count,
                last_built_at=s.last_built_at,
            )
            for s in states
        ]
    )


@router.post("/reindex", response_model=RagReindexOut)
def reindex_rag(body: RagReindexIn, db: Session = Depends(get_db)) -> RagReindexOut:
    result = indexer.reindex_corpus(db, body.corpus.value)
    return RagReindexOut(**result)

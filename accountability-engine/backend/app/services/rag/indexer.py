import time
import uuid

from sqlalchemy.orm import Session

from app.config import settings
from app.db.repositories import commitments as commitments_repo
from app.db.repositories import meetings as meetings_repo
from app.db.repositories import people as people_repo
from app.db.repositories import rag as rag_repo
from app.services.rag import chunkers, leann_service


def index_meeting(db: Session, meeting_id: uuid.UUID) -> dict:
    segments = meetings_repo.get_segments_for_meeting(db, meeting_id)
    documents = [
        chunkers.segment_to_chunk(seg, str(meeting_id))
        for seg in segments
    ]
    index_path = chunkers.corpus_index_path("transcripts")
    try:
        count = leann_service.append_to_index(index_path, documents)
        state = rag_repo.get_index_state(db, "transcripts")
        total = (state.chunk_count if state else 0) + count
    except ValueError:
        all_segments = meetings_repo.list_all_segments(db)
        all_documents = [
            chunkers.segment_to_chunk(seg, str(seg.meeting_id))
            for seg in all_segments
        ]
        count = leann_service.build_index(index_path, all_documents)
        total = count
    rag_repo.upsert_index_state(
        db,
        corpus="transcripts",
        index_path=index_path,
        chunk_count=total,
        backend=settings.leann_backend,
    )
    db.commit()
    return {
        "corpus": "transcripts",
        "meeting_id": meeting_id,
        "chunks_indexed": count,
        "index_path": index_path,
    }


def index_commitment(db: Session, commitment_id: uuid.UUID) -> dict:
    commitment = commitments_repo.get_commitment(db, commitment_id)
    if commitment is None:
        raise ValueError(f"Commitment not found: {commitment_id}")
    owner_name = commitment.owner.display_name if commitment.owner else None
    documents = [chunkers.commitment_to_chunk(commitment, owner_name)]
    index_path = chunkers.corpus_index_path("commitments")
    try:
        count = leann_service.append_to_index(index_path, documents)
        state = rag_repo.get_index_state(db, "commitments")
        total = (state.chunk_count if state else 0) + count
    except ValueError:
        commitments = commitments_repo.list_commitments(db)
        all_documents = []
        for c in commitments:
            owner = people_repo.get_person(db, c.owner_id) if c.owner_id else None
            all_documents.append(
                chunkers.commitment_to_chunk(c, owner.display_name if owner else None)
            )
        count = leann_service.build_index(index_path, all_documents)
        total = count
    rag_repo.upsert_index_state(
        db,
        corpus="commitments",
        index_path=index_path,
        chunk_count=total,
        backend=settings.leann_backend,
    )
    db.commit()
    return {
        "corpus": "commitments",
        "commitment_id": commitment_id,
        "chunks_indexed": count,
        "index_path": index_path,
    }


def reindex_corpus(db: Session, corpus: str) -> dict:
    start = time.perf_counter()
    chunks_indexed = 0

    if corpus in ("transcripts", "all"):
        segments = meetings_repo.list_all_segments(db)
        documents = [
            chunkers.segment_to_chunk(seg, str(seg.meeting_id))
            for seg in segments
        ]
        index_path = chunkers.corpus_index_path("transcripts")
        chunks_indexed += leann_service.build_index(index_path, documents)
        rag_repo.upsert_index_state(
            db,
            corpus="transcripts",
            index_path=index_path,
            chunk_count=chunks_indexed,
            backend=settings.leann_backend,
        )

    if corpus in ("commitments", "all"):
        commitments = commitments_repo.list_commitments(db)
        documents = []
        for c in commitments:
            owner = people_repo.get_person(db, c.owner_id) if c.owner_id else None
            documents.append(
                chunkers.commitment_to_chunk(c, owner.display_name if owner else None)
            )
        index_path = chunkers.corpus_index_path("commitments")
        c_count = leann_service.build_index(index_path, documents)
        chunks_indexed += c_count
        rag_repo.upsert_index_state(
            db,
            corpus="commitments",
            index_path=index_path,
            chunk_count=c_count,
            backend=settings.leann_backend,
        )

    db.commit()
    duration_ms = int((time.perf_counter() - start) * 1000)
    return {"corpus": corpus, "chunks_indexed": chunks_indexed, "duration_ms": duration_ms}

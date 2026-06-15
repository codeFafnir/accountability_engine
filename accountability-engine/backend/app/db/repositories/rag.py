from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import RagIndexState


def get_index_state(db: Session, corpus: str) -> RagIndexState | None:
    stmt = select(RagIndexState).where(RagIndexState.corpus == corpus)
    return db.scalar(stmt)


def list_index_states(db: Session) -> list[RagIndexState]:
    return list(db.scalars(select(RagIndexState)))


def upsert_index_state(
    db: Session,
    corpus: str,
    index_path: str,
    chunk_count: int,
    backend: str,
) -> RagIndexState:
    state = get_index_state(db, corpus)
    if state is None:
        state = RagIndexState(corpus=corpus, index_path=index_path, backend=backend)
        db.add(state)
    state.index_path = index_path
    state.chunk_count = chunk_count
    state.last_built_at = datetime.now(timezone.utc)
    state.backend = backend
    db.flush()
    return state

from pathlib import Path

from leann import LeannBuilder, LeannSearcher

from app.config import settings


def _builder() -> LeannBuilder:
    return LeannBuilder(
        backend_name=settings.leann_backend,
        embedding_model="sentence-transformers/all-MiniLM-L6-v2",
        dimensions=384,
        is_compact=False,
        is_recompute=True,
    )


def build_index(index_path: str, documents: list[dict]) -> int:
    if not documents:
        return 0
    builder = _builder()
    for doc in documents:
        builder.add_text(doc["text"], metadata=doc["metadata"])
    Path(index_path).parent.mkdir(parents=True, exist_ok=True)
    builder.build_index(index_path)
    return len(documents)


def append_to_index(index_path: str, documents: list[dict]) -> int:
    if not documents:
        return 0
    path = Path(index_path)
    builder = _builder()
    for doc in documents:
        builder.add_text(doc["text"], metadata=doc["metadata"])
    meta_path = Path(f"{index_path}.meta.json")
    if meta_path.exists():
        try:
            builder.update_index(index_path)
        except ValueError:
            return build_index(index_path, documents)
    else:
        builder.build_index(index_path)
    return len(documents)


def search_index(
    index_path: str,
    query: str,
    top_k: int,
    metadata_filters: dict | None = None,
) -> list[dict]:
    if not Path(f"{index_path}.meta.json").exists():
        return []
    fetch_k = top_k * 5 if metadata_filters else top_k
    with LeannSearcher(index_path) as searcher:
        results = searcher.search(query, top_k=fetch_k)
    hits = [
        {
            "score": float(r.score),
            "text": r.text,
            "metadata": dict(r.metadata),
        }
        for r in results
    ]
    if not metadata_filters:
        return hits[:top_k]
    filtered: list[dict] = []
    for hit in hits:
        meta = hit["metadata"]
        if all(meta.get(key) == value for key, value in metadata_filters.items()):
            filtered.append(hit)
        if len(filtered) >= top_k:
            break
    return filtered

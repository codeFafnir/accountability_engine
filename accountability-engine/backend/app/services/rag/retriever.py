from app.services.rag import chunkers, leann_service


def _build_metadata_filters(filters: dict | None) -> dict | None:
    if not filters:
        return None
    meta_filters: dict = {}
    if filters.get("meeting_id"):
        meta_filters["meeting_id"] = str(filters["meeting_id"])
    if filters.get("owner_id"):
        meta_filters["owner_id"] = str(filters["owner_id"])
    if filters.get("speaker_label"):
        meta_filters["speaker_label"] = filters["speaker_label"]
    return meta_filters or None


def search(
    query: str,
    corpus: str,
    top_k: int,
    filters: dict | None = None,
) -> list[dict]:
    metadata_filters = _build_metadata_filters(filters)
    results: list[dict] = []

    if corpus in ("transcripts", "all"):
        index_path = chunkers.corpus_index_path("transcripts")
        for hit in leann_service.search_index(index_path, query, top_k, metadata_filters):
            hit["metadata"]["corpus"] = "transcripts"
            results.append(hit)

    if corpus in ("commitments", "all"):
        index_path = chunkers.corpus_index_path("commitments")
        for hit in leann_service.search_index(index_path, query, top_k, metadata_filters):
            hit["metadata"]["corpus"] = "commitments"
            results.append(hit)

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:top_k]


def build_context_pack(
    use_case: str,
    meeting_id: str | None,
    query_text: str,
    owner_id: str | None = None,
    top_k: int = 5,
) -> dict:
    filters: dict = {}
    if meeting_id:
        filters["meeting_id"] = meeting_id
    if owner_id:
        filters["owner_id"] = owner_id

    transcript_hits = search(query_text, "transcripts", top_k, filters)
    commitment_hits = search(query_text, "commitments", top_k, filters)

    retrieved_transcript_lines = [
        {
            "speaker_label": h["metadata"].get("speaker_label", ""),
            "text": h["text"],
            "segment_index": h["metadata"].get("segment_index"),
            "score": h["score"],
        }
        for h in transcript_hits
    ]
    retrieved_commitments = [
        {
            "commitment_id": h["metadata"].get("commitment_id"),
            "description": h["text"],
            "deadline_at": h["metadata"].get("deadline_at"),
            "status": h["metadata"].get("status"),
            "score": h["score"],
        }
        for h in commitment_hits
    ]

    token_estimate = sum(len(t["text"].split()) for t in retrieved_transcript_lines) * 2
    token_estimate += sum(len(c["description"].split()) for c in retrieved_commitments) * 2

    return {
        "use_case": use_case,
        "retrieved_transcript_lines": retrieved_transcript_lines,
        "retrieved_commitments": retrieved_commitments,
        "token_estimate": token_estimate,
    }

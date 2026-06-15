import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.db.repositories import commitments as commitments_repo
from app.db.repositories import meetings as meetings_repo
from app.db.repositories import people as people_repo
from app.db.repositories.base import log_audit_event
from app.models.entities import Commitment, CommitmentStatus, ResolutionStatus
from app.services.dedup import find_duplicates_for_new
from app.services.guardrails.citations import find_matching_segment
from app.services.guardrails.escalation import compute_escalation_level, compute_tone_level
from app.services.guardrails.sensitivity import is_informal_text
from app.services.speaker_identity import get_alias_for_owner_label, get_person_for_label


_WEEKDAY_NAMES = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}

_RELATIVE_KEYWORDS = {"today": 0, "tomorrow": 1, "eod": 0, "end of day": 0}


def parse_deadline(raw: str) -> datetime | None:
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", raw.strip(), flags=re.IGNORECASE)
    # Strip leading weekday prefix like "Wednesday, May 28"
    cleaned_no_day = re.sub(r"^[A-Za-z]+,\s*", "", cleaned)

    try:
        return datetime.fromisoformat(cleaned_no_day).replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    now = datetime.now(timezone.utc)
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%B %d", "%b %d, %Y", "%b %d"):
        for candidate in (cleaned_no_day, cleaned):
            try:
                parsed = datetime.strptime(candidate, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if fmt in ("%B %d", "%b %d"):
                parsed = parsed.replace(year=now.year)
            return parsed

    # Relative keywords: today, tomorrow, eod
    lower = cleaned.lower().strip()
    for keyword, offset in _RELATIVE_KEYWORDS.items():
        if lower == keyword:
            return (now + timedelta(days=offset)).replace(
                hour=23, minute=59, second=59, microsecond=0
            )

    # Bare weekday name: "Wednesday", "Friday", etc.
    weekday = _WEEKDAY_NAMES.get(lower)
    if weekday is not None:
        days_ahead = (weekday - now.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7  # "Wednesday" means next Wednesday if today is Wednesday
        return (now + timedelta(days=days_ahead)).replace(
            hour=23, minute=59, second=59, microsecond=0
        )

    raise ValueError(f"Could not parse deadline date: {raw!r}")


def normalize_description(description: str) -> str:
    cleaned = description.strip().lower()
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"[.!?,;:\"'()\[\]-]+$", "", cleaned)
    cleaned = re.sub(r"^[.!?,;:\"'()\[\]-]+", "", cleaned)
    return cleaned.strip()


def _is_earlier_deadline(candidate: datetime | None, current: datetime | None) -> bool:
    if candidate is None:
        return False
    if current is None:
        return True
    return candidate < current


def _status_priority(status: CommitmentStatus) -> int:
    order = {
        CommitmentStatus.overdue: 0,
        CommitmentStatus.due_today: 1,
        CommitmentStatus.approaching: 2,
        CommitmentStatus.disputed: 3,
        CommitmentStatus.pending_identity: 4,
        CommitmentStatus.open: 5,
        CommitmentStatus.on_track: 6,
        CommitmentStatus.completed: 7,
        CommitmentStatus.renegotiated: 8,
        CommitmentStatus.withdrawn: 9,
    }
    return order.get(status, 10)


def _pick_representative_commitment(existing: Commitment, candidate: Commitment) -> Commitment:
    if _is_earlier_deadline(candidate.deadline_at, existing.deadline_at):
        return candidate
    if candidate.deadline_at == existing.deadline_at and _status_priority(candidate.status) < _status_priority(existing.status):
        return candidate
    return existing


def _tfidf_dedup_items(items: list[dict], threshold: float = 0.82) -> list[dict]:
    """Within a list of extracted items (same speaker), remove near-duplicates via TF-IDF."""
    if len(items) < 2:
        return items

    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity as _cosine_sim

    _STOP = [
        "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "will", "be", "is", "are", "was", "were",
        "have", "has", "had", "do", "does", "did", "i", "you", "he", "she",
        "it", "we", "they", "that", "this", "those", "these",
    ]

    def _norm(text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r"[^a-z0-9\s]", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    def _deadline(item: dict) -> datetime | None:
        raw = item.get("deadline", {}).get("date")
        try:
            return parse_deadline(raw) if raw else None
        except ValueError:
            return None

    texts = [_norm(item.get("description", "")) for item in items]
    try:
        vec = TfidfVectorizer(stop_words=_STOP, min_df=1, ngram_range=(1, 2))
        matrix = vec.fit_transform(texts)
    except ValueError:
        return items

    sim: np.ndarray = _cosine_sim(matrix)
    eliminated: set[int] = set()

    for i in range(len(items)):
        if i in eliminated:
            continue
        for j in range(i + 1, len(items)):
            if j in eliminated:
                continue
            if float(sim[i, j]) < threshold:
                continue
            # Keep the item with the earlier deadline; tie → keep i (earlier in list)
            dl_i, dl_j = _deadline(items[i]), _deadline(items[j])
            if _is_earlier_deadline(dl_j, dl_i):
                eliminated.add(i)
                break  # i is gone; no point checking more j values against it
            else:
                eliminated.add(j)

    return [item for idx, item in enumerate(items) if idx not in eliminated]


def dedupe_extracted_items(extracted: list[dict]) -> list[dict]:
    # Pass 1: exact normalized-description dedup per speaker label
    best_by_key: dict[tuple[str, str], dict] = {}

    for item in extracted:
        if item.get("informal") or is_informal_text(item.get("description", "")):
            continue

        owner_label = item.get("owner", {}).get("speaker_label", "")
        key = (normalize_description(item.get("description", "")), owner_label)
        existing = best_by_key.get(key)
        if existing is None:
            best_by_key[key] = item
            continue

        deadline_raw = item.get("deadline", {}).get("date")
        try:
            candidate_deadline = parse_deadline(deadline_raw) if deadline_raw else None
        except ValueError:
            candidate_deadline = None
        existing_deadline_raw = existing.get("deadline", {}).get("date")
        try:
            existing_deadline = parse_deadline(existing_deadline_raw) if existing_deadline_raw else None
        except ValueError:
            existing_deadline = None
        if _is_earlier_deadline(candidate_deadline, existing_deadline):
            best_by_key[key] = item

    exact_deduped = list(best_by_key.values())

    # Pass 2: TF-IDF fuzzy dedup within each speaker-label group
    by_speaker: dict[str, list[dict]] = {}
    for item in exact_deduped:
        label = item.get("owner", {}).get("speaker_label", "")
        by_speaker.setdefault(label, []).append(item)

    result: list[dict] = []
    for items in by_speaker.values():
        result.extend(_tfidf_dedup_items(items))

    return result


def dedupe_commitments(commitments: list[Commitment]) -> list[Commitment]:
    groups: dict[tuple[str, str | None], Commitment] = {}

    for commitment in commitments:
        owner_key = str(commitment.owner_id) if commitment.owner_id else None
        key = (normalize_description(commitment.description), owner_key)
        existing = groups.get(key)
        if existing is None:
            groups[key] = commitment
            continue
        groups[key] = _pick_representative_commitment(existing, commitment)

    return list(groups.values())


def build_graph_json(db: Session) -> dict:
    nodes: list[dict] = []
    edges: list[dict] = []

    for person in people_repo.list_people(db):
        nodes.append(
            {
                "id": f"person:{person.id}",
                "type": "person",
                "label": person.display_name,
                "status": None,
                "deadline_at": None,
                "meeting_id": None,
                "meeting_title": None,
            }
        )

    meeting_cache: dict[uuid.UUID, str] = {}

    commitments = dedupe_commitments(commitments_repo.list_commitments(db))

    for commitment in commitments:
        if commitment.meeting_id not in meeting_cache:
            meeting = meetings_repo.get_meeting(db, commitment.meeting_id)
            meeting_cache[commitment.meeting_id] = meeting.title if meeting else ""
        meeting_title = meeting_cache[commitment.meeting_id]

        # Compute live status from deadline so the graph reflects urgency even between
        # hourly beat runs. Terminal / manual states are left unchanged.
        _live_status = commitment.status
        if commitment.status not in (
            CommitmentStatus.completed,
            CommitmentStatus.withdrawn,
            CommitmentStatus.disputed,
            CommitmentStatus.renegotiated,
            CommitmentStatus.pending_identity,
        ) and not commitment.disputed:
            from app.services.guardrails.escalation import compute_status_from_deadline
            _live_status, _ = compute_status_from_deadline(commitment.deadline_at)

        owner_label = None
        if commitment.status == CommitmentStatus.pending_identity and commitment.citations:
            owner_label = commitment.citations[0].speaker_label
        label = commitment.description
        if owner_label and commitment.status == CommitmentStatus.pending_identity:
            label = f"{commitment.description}\n{owner_label}"
        nodes.append(
            {
                "id": f"commitment:{commitment.id}",
                "type": "commitment",
                "label": label,
                "status": _live_status.value,
                "deadline_at": commitment.deadline_at,
                "speaker_label": owner_label,
                "meeting_id": str(commitment.meeting_id),
                "meeting_title": meeting_title,
            }
        )
        if commitment.owner_id:
            edges.append(
                {
                    "id": str(uuid.uuid4()),
                    "source": f"person:{commitment.owner_id}",
                    "target": f"commitment:{commitment.id}",
                    "type": "owns",
                }
            )
        # Co-owners from merged duplicates — each shows an "owns" edge
        co_owner_person_ids = {co.person_id for co in commitment.co_owners}
        for co_person_id in co_owner_person_ids:
            if co_person_id != commitment.owner_id:
                edges.append(
                    {
                        "id": str(uuid.uuid4()),
                        "source": f"person:{co_person_id}",
                        "target": f"commitment:{commitment.id}",
                        "type": "owns",
                    }
                )
        for dep in commitment.dependencies:
            edges.append(
                {
                    "id": str(uuid.uuid4()),
                    "source": f"person:{dep.blocked_person_id}",
                    "target": f"commitment:{commitment.id}",
                    "type": "blocked_by",
                }
            )

    return {"nodes": nodes, "edges": edges}


def persist_stage1_commitments(
    db: Session,
    meeting_id: uuid.UUID,
    extracted: list[dict],
    gemini_request_id: str | None,
    gemini_model: str | None,
) -> list[Commitment]:
    segments = meetings_repo.get_segments_for_meeting(db, meeting_id)
    created: list[Commitment] = []
    deduped = dedupe_extracted_items(extracted)

    for item in deduped:
        owner_label = item.get("owner", {}).get("speaker_label", "")
        owner = get_person_for_label(db, meeting_id, owner_label)
        alias = get_alias_for_owner_label(db, meeting_id, owner_label)

        status = CommitmentStatus.open
        if owner is None or (
            alias
            and alias.resolution_status
            not in (ResolutionStatus.auto, ResolutionStatus.confirmed)
        ):
            status = CommitmentStatus.pending_identity

        deadline_raw = item.get("deadline", {}).get("date")
        try:
            deadline_at = parse_deadline(deadline_raw) if deadline_raw else None
        except ValueError:
            deadline_at = None

        tone = compute_tone_level(deadline_at)
        commitment = commitments_repo.create_commitment(
            db,
            meeting_id=meeting_id,
            description=item["description"],
            owner_id=owner.id if owner else None,
            deadline_at=deadline_at,
            status=status,
            escalation_level=compute_escalation_level(tone),
            informal_filtered=False,
            extraction_confidence=item.get("confidence"),
            gemini_request_id=gemini_request_id,
            gemini_model=gemini_model,
        )

        transcript_ref = item.get("transcript_ref", {})
        quote = transcript_ref.get("quote", "")
        seg_index = transcript_ref.get("segment_index")
        segment = find_matching_segment(segments, quote, seg_index)
        if segment and quote:
            commitments_repo.create_citation(
                db,
                commitment_id=commitment.id,
                segment_id=segment.id,
                excerpt=quote,
                speaker_label=transcript_ref.get("speaker_label", segment.speaker_label),
            )

        for dep_label in item.get("dependents", []):
            dep_speaker = dep_label.get("speaker_label") if isinstance(dep_label, dict) else dep_label
            dep_person = get_person_for_label(db, meeting_id, dep_speaker)
            if dep_person:
                commitments_repo.create_dependency(
                    db,
                    commitment_id=commitment.id,
                    blocked_person_id=dep_person.id,
                )

        log_audit_event(
            db,
            entity_type="commitment",
            entity_id=str(commitment.id),
            event_type="commitment_created",
            payload={"description": commitment.description, "owner_label": owner_label},
        )
        created.append(commitment)

    # Cross-meeting dedup: find newly created commitments that duplicate existing ones
    # from earlier meetings. When found, add the new commitment's owner as a co-owner
    # on the existing canonical commitment and soft-delete the duplicate.
    if created:
        existing = commitments_repo.list_commitments(db)
        existing_prior = [c for c in existing if c.id not in {n.id for n in created}]
        duplicate_pairs = find_duplicates_for_new(created, existing_prior)

        merged_ids: set[uuid.UUID] = set()
        for canonical, duplicate in duplicate_pairs:
            if duplicate.id in merged_ids:
                continue

            same_owner = (
                canonical.owner_id is not None
                and canonical.owner_id == duplicate.owner_id
            )

            if same_owner:
                # Same person has two near-identical commitments — withdraw the duplicate
                commitments_repo.update_commitment_status(
                    db, duplicate.id, status=CommitmentStatus.withdrawn
                )
                log_audit_event(
                    db,
                    entity_type="commitment",
                    entity_id=str(canonical.id),
                    event_type="commitment_merged",
                    payload={
                        "merged_commitment_id": str(duplicate.id),
                        "reason": "same_owner_duplicate",
                    },
                )
            else:
                # Different owners share the same task — add co-ownership edges
                if duplicate.owner_id is not None:
                    commitments_repo.add_co_owner(db, canonical.id, duplicate.owner_id)
                if canonical.owner_id is not None:
                    commitments_repo.add_co_owner(db, canonical.id, canonical.owner_id)
                log_audit_event(
                    db,
                    entity_type="commitment",
                    entity_id=str(canonical.id),
                    event_type="commitment_merged",
                    payload={
                        "merged_commitment_id": str(duplicate.id),
                        "co_owner_id": str(duplicate.owner_id) if duplicate.owner_id else None,
                    },
                )

            # Remove duplicate from the returned list so callers don't act on it
            merged_ids.add(duplicate.id)

        created = [c for c in created if c.id not in merged_ids]

    return created

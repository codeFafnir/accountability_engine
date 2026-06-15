from pathlib import Path

from app.config import settings
from app.models.entities import Commitment, TranscriptSegment


def segment_to_chunk(segment: TranscriptSegment, meeting_id: str) -> dict:
    text = f"{segment.speaker_label}: {segment.text}"
    chunk_id = f"{meeting_id}:{segment.segment_index}"
    return {
        "text": text,
        "metadata": {
            "id": chunk_id,
            "corpus": "transcripts",
            "meeting_id": meeting_id,
            "segment_index": segment.segment_index,
            "speaker_label": segment.speaker_label,
            "start_ms": segment.start_ms,
            "end_ms": segment.end_ms,
        },
    }


def commitment_to_chunk(commitment: Commitment, owner_name: str | None) -> dict:
    owner = owner_name or "Unknown"
    deadline = commitment.deadline_at.isoformat() if commitment.deadline_at else "none"
    text = f"{owner}: {commitment.description} (due {deadline})"
    return {
        "text": text,
        "metadata": {
            "id": str(commitment.id),
            "corpus": "commitments",
            "commitment_id": str(commitment.id),
            "meeting_id": str(commitment.meeting_id),
            "owner_id": str(commitment.owner_id) if commitment.owner_id else None,
            "status": commitment.status.value,
            "deadline_at": deadline if commitment.deadline_at else None,
        },
    }


def corpus_index_path(corpus: str) -> str:
    base = Path(settings.leann_index_dir)
    return str(base / f"{corpus}.leann")

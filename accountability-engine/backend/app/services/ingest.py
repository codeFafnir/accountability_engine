import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db.repositories import meetings as meetings_repo
from app.db.repositories.base import log_audit_event
from app.models.entities import CommitmentStatus, ResolutionStatus
from app.services.calendar import context_builder, link_meeting
from app.services.commitment_graph import persist_stage1_commitments
from app.services.llm import stage1_extract
from app.services.rag import indexer, retriever
from app.services.speaker_identity import resolve_speaker_labels
from app.services.task_enqueue import enqueue_post_ingest_tasks
from app.services.zoom_vtt_parser import parse_zoom_vtt, segments_to_dicts


def ingest_vtt(
    db: Session,
    raw: bytes,
    title: str | None = None,
    occurred_at: datetime | None = None,
    save_path: str | None = None,
) -> dict:
    parsed = parse_zoom_vtt(raw)
    if not parsed.validation.valid:
        raise ValueError(
            f"VTT validation failed: speaker cue ratio {parsed.validation.speaker_cue_ratio:.2f} < 0.8"
        )

    segment_dicts = segments_to_dicts(parsed.segments)
    speaker_labels = sorted({s["speaker_label"] for s in segment_dicts})

    meeting = meetings_repo.create_meeting(
        db,
        title=title or "Untitled meeting",
        occurred_at=occurred_at,
        source_type="zoom_vtt",
        raw_vtt_path=save_path,
    )
    meetings_repo.create_segments(db, meeting.id, segment_dicts)

    if save_path is None:
        upload_dir = Path(settings.upload_dir)
        upload_dir.mkdir(parents=True, exist_ok=True)
        vtt_path = upload_dir / f"{meeting.id}.vtt"
        vtt_path.write_bytes(raw)
        meeting.raw_vtt_path = str(vtt_path)

    indexer.index_meeting(db, meeting.id)
    link_meeting.link_meeting_to_calendar(db, meeting.id)

    attendees = link_meeting.calendar_attendees_for_meeting(db, meeting)
    resolved = resolve_speaker_labels(
        db,
        transcript_labels=speaker_labels,
        meeting_id=meeting.id,
        calendar_attendees=attendees,
    )

    segments = meetings_repo.get_segments_for_meeting(db, meeting.id)
    transcript_segments = [
        {
            "speaker_label": s.speaker_label,
            "text": s.text,
            "segment_index": s.segment_index,
        }
        for s in segments
    ]

    rag_context = retriever.build_context_pack(
        use_case="stage1_extract",
        meeting_id=str(meeting.id),
        query_text=" ".join(s["text"] for s in transcript_segments[:20]),
    )

    owner_contexts = []
    for alias in resolved:
        if alias.person_id:
            owner_contexts.append(
                context_builder.owner_calendar_context(
                    db,
                    uuid.UUID(alias.person_id),
                    None,
                    meeting.id,
                )
            )

    stage1_payload = {
        "transcript_segments": transcript_segments,
        "rag_context": rag_context,
        "meeting_calendar": {
            "linked_event_title": None,
            "occurred_at": occurred_at.isoformat() if occurred_at else None,
            "attendees": [a.get("email") for a in attendees],
        },
        "owner_calendar_contexts": owner_contexts,
    }

    llm_result = stage1_extract.run_stage1_extract(stage1_payload)
    created = persist_stage1_commitments(
        db,
        meeting.id,
        llm_result["parsed"].get("commitments", []),
        llm_result.get("request_id"),
        llm_result.get("model"),
    )

    for commitment in created:
        indexer.index_commitment(db, commitment.id)

    log_audit_event(
        db,
        entity_type="meeting",
        entity_id=str(meeting.id),
        event_type="ingest_complete",
        payload={"rag_context": rag_context, "llm_request_id": llm_result.get("request_id")},
    )

    db.commit()

    enqueue_post_ingest_tasks(str(meeting.id))

    unresolved = [
        {"label": r.transcript_label, "status": r.resolution_status.value}
        for r in resolved
        if r.resolution_status
        not in (ResolutionStatus.auto, ResolutionStatus.confirmed)
    ]
    pending_identity = sum(1 for c in created if c.status == CommitmentStatus.pending_identity)

    return {
        "meeting_id": meeting.id,
        "segment_count": len(segment_dicts),
        "speaker_labels": speaker_labels,
        "unresolved_speakers": unresolved,
        "commitment_count": len(created),
        "pending_identity_count": pending_identity,
    }

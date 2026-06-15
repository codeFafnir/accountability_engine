"""Verify E2E demo VTT ingest and print expected UI modes."""

from pathlib import Path

from app.config import settings
from app.models.entities import CommitmentStatus, ResolutionStatus
from app.services.ingest import ingest_vtt
from app.db.session import SessionLocal


FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "e2e_demo_meeting.vtt"


def main() -> None:
    settings.ensure_dirs()
    raw = FIXTURE.read_bytes()
    db = SessionLocal()
    try:
        result = ingest_vtt(
            db,
            raw,
            title="E2E Demo — Sprint Planning",
            occurred_at=None,
        )
        print("=== Ingest result ===")
        print(f"Meeting ID: {result['meeting_id']}")
        print(f"Segments:   {result['segment_count']}")
        print(f"Commitments:{result['commitment_count']}")
        print(f"Pending identity: {result['pending_identity_count']}")
        print()
        print("Unresolved speakers:")
        for s in result["unresolved_speakers"]:
            print(f"  - {s['label']}: {s['status']}")
        print()
        print("Open UI:")
        print(f"  http://localhost:5173/meetings/{result['meeting_id']}")
        print(f"  http://localhost:5173/")
    finally:
        db.close()


if __name__ == "__main__":
    main()

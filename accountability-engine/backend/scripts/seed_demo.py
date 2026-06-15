"""Seed demo data for offline pilot demo (no Discord/Google required)."""

from pathlib import Path

from app.config import settings
from app.db.session import SessionLocal
from app.db.repositories import people as people_repo
from app.services.ingest import ingest_vtt


def main() -> None:
    settings.ensure_dirs()
    fixture = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "sample.vtt"
    raw = fixture.read_bytes()
    db = SessionLocal()
    try:
        for name, email, discord_id in [
            ("Jake Smith", "jake@example.com", "100001"),
            ("Priya Patel", "priya@example.com", "100002"),
        ]:
            if people_repo.get_person_by_email(db, email) is None:
                people_repo.create_person(db, display_name=name, email=email, discord_user_id=discord_id)
        db.commit()
        result = ingest_vtt(db, raw, title="Demo sprint planning")
        print(f"Seeded meeting {result['meeting_id']} with {result['commitment_count']} commitments")
    finally:
        db.close()


if __name__ == "__main__":
    main()

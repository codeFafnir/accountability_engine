import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import CommitmentStatus, Person, ResolutionStatus, SpeakerAlias


def create_person(
    db: Session,
    display_name: str,
    email: str | None = None,
    discord_user_id: str | None = None,
    transcript_aliases: list[str] | None = None,
) -> Person:
    person = Person(
        display_name=display_name,
        email=email,
        discord_user_id=discord_user_id,
        transcript_aliases=transcript_aliases or [],
    )
    db.add(person)
    db.flush()
    return person


def update_person(
    db: Session,
    person_id: uuid.UUID,
    display_name: str | None = None,
    email: str | None = None,
    discord_user_id: str | None = None,
    transcript_aliases: list[str] | None = None,
) -> Person | None:
    person = get_person(db, person_id)
    if person is None:
        return None
    if display_name is not None:
        person.display_name = display_name
    if email is not None:
        person.email = email
    if discord_user_id is not None:
        person.discord_user_id = discord_user_id
    if transcript_aliases is not None:
        person.transcript_aliases = transcript_aliases
    db.flush()
    return person


def delete_person(db: Session, person_id: uuid.UUID) -> bool:
    from sqlalchemy import delete, update

    from app.models.entities import CalendarEvent, Commitment, CommitmentDependency, SpeakerAlias

    person = get_person(db, person_id)
    if person is None:
        return False

    db.execute(delete(SpeakerAlias).where(SpeakerAlias.person_id == person_id))
    db.execute(
        update(CalendarEvent)
        .where(CalendarEvent.person_id == person_id)
        .values(person_id=None)
    )
    db.execute(
        delete(CommitmentDependency).where(CommitmentDependency.blocked_person_id == person_id)
    )
    db.execute(
        update(Commitment)
        .where(Commitment.owner_id == person_id)
        .values(owner_id=None, status=CommitmentStatus.pending_identity)
    )
    db.delete(person)
    db.flush()
    return True


def get_global_alias(db: Session, transcript_label: str) -> SpeakerAlias | None:
    stmt = select(SpeakerAlias).where(
        SpeakerAlias.transcript_label == transcript_label,
        SpeakerAlias.meeting_id.is_(None),
        SpeakerAlias.resolution_status.in_(
            (ResolutionStatus.confirmed, ResolutionStatus.auto)
        ),
        SpeakerAlias.person_id.isnot(None),
    )
    return db.scalar(stmt)


def upsert_global_alias(
    db: Session,
    transcript_label: str,
    person_id: uuid.UUID,
    resolution_source: str = "team_roster",
) -> SpeakerAlias:
    stmt = select(SpeakerAlias).where(
        SpeakerAlias.transcript_label == transcript_label,
        SpeakerAlias.meeting_id.is_(None),
    )
    alias = db.scalar(stmt)
    if alias is None:
        alias = SpeakerAlias(
            transcript_label=transcript_label,
            meeting_id=None,
        )
        db.add(alias)
    alias.person_id = person_id
    alias.resolution_status = ResolutionStatus.confirmed
    alias.resolution_source = resolution_source
    alias.match_confidence = 1.0
    alias.confirmed_at = datetime.now(timezone.utc)
    db.flush()
    return alias


def sync_person_transcript_aliases(
    db: Session,
    person_id: uuid.UUID,
    aliases: list[str],
) -> None:
    for label in aliases:
        normalized = label.strip()
        if normalized:
            upsert_global_alias(db, normalized, person_id, resolution_source="team_roster")


def get_person(db: Session, person_id: uuid.UUID) -> Person | None:
    return db.get(Person, person_id)


def get_person_by_email(db: Session, email: str) -> Person | None:
    stmt = select(Person).where(Person.email == email)
    return db.scalar(stmt)


def get_person_by_discord_id(db: Session, discord_user_id: str) -> Person | None:
    stmt = select(Person).where(Person.discord_user_id == discord_user_id)
    return db.scalar(stmt)


def list_people(db: Session) -> list[Person]:
    return list(db.scalars(select(Person).order_by(Person.display_name)))


def update_person_google_token(db: Session, person_id: uuid.UUID, refresh_token: str) -> Person | None:
    person = get_person(db, person_id)
    if person is None:
        return None
    person.google_refresh_token = refresh_token
    db.flush()
    return person


def upsert_speaker_alias(
    db: Session,
    transcript_label: str,
    meeting_id: uuid.UUID | None,
    person_id: uuid.UUID | None,
    resolution_status: ResolutionStatus,
    resolution_source: str | None,
    match_confidence: float,
    evidence: dict | None,
) -> SpeakerAlias:
    stmt = select(SpeakerAlias).where(
        SpeakerAlias.transcript_label == transcript_label,
        SpeakerAlias.meeting_id == meeting_id,
    )
    alias = db.scalar(stmt)
    if alias is None:
        alias = SpeakerAlias(
            transcript_label=transcript_label,
            meeting_id=meeting_id,
        )
        db.add(alias)
    alias.person_id = person_id
    alias.resolution_status = resolution_status
    alias.resolution_source = resolution_source
    alias.match_confidence = match_confidence
    alias.evidence = evidence
    if resolution_status in (ResolutionStatus.confirmed, ResolutionStatus.auto):
        alias.confirmed_at = datetime.now(timezone.utc)
    db.flush()
    return alias


def get_aliases_for_meeting(db: Session, meeting_id: uuid.UUID) -> list[SpeakerAlias]:
    stmt = select(SpeakerAlias).where(SpeakerAlias.meeting_id == meeting_id)
    return list(db.scalars(stmt))


def get_alias_for_label(
    db: Session,
    meeting_id: uuid.UUID,
    transcript_label: str,
) -> SpeakerAlias | None:
    stmt = select(SpeakerAlias).where(
        SpeakerAlias.meeting_id == meeting_id,
        SpeakerAlias.transcript_label == transcript_label,
    )
    return db.scalar(stmt)


def confirm_speaker_alias(
    db: Session,
    meeting_id: uuid.UUID,
    transcript_label: str,
    person_id: uuid.UUID,
) -> SpeakerAlias | None:
    alias = get_alias_for_label(db, meeting_id, transcript_label)
    if alias is None:
        alias = SpeakerAlias(
            transcript_label=transcript_label,
            meeting_id=meeting_id,
        )
        db.add(alias)
    alias.person_id = person_id
    alias.resolution_status = ResolutionStatus.confirmed
    alias.resolution_source = "manual_confirm"
    alias.match_confidence = 1.0
    alias.confirmed_at = datetime.now(timezone.utc)
    db.flush()
    upsert_global_alias(db, transcript_label, person_id, resolution_source="manual_confirm")
    promote_commitments_for_speaker(db, meeting_id, transcript_label, person_id)
    return alias


def promote_commitments_for_speaker(
    db: Session,
    meeting_id: uuid.UUID,
    transcript_label: str,
    person_id: uuid.UUID,
) -> int:
    from app.models.entities import Commitment, TranscriptCitation
    from app.services.speaker_identity import match_transcript_label

    stmt = (
        select(Commitment)
        .options(joinedload(Commitment.citations))
        .where(
            Commitment.meeting_id == meeting_id,
            Commitment.status == CommitmentStatus.pending_identity,
        )
    )
    promoted = 0
    for commitment in db.scalars(stmt).unique():
        labels = {
            match_transcript_label(db, meeting_id, citation.speaker_label)
            for citation in commitment.citations
        }
        if transcript_label not in labels:
            continue
        commitment.owner_id = person_id
        commitment.status = CommitmentStatus.open
        promoted += 1
    db.flush()
    return promoted

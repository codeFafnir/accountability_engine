import uuid
from dataclasses import dataclass

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from app.db.repositories import people as people_repo
from app.models.entities import Person, ResolutionStatus
from app.services.guardrails.sensitivity import is_blocked_label
from app.services.discord_client import fetch_discord_directory


@dataclass(frozen=True)
class ResolvedAlias:
    transcript_label: str
    person_id: str | None
    resolution_status: ResolutionStatus
    resolution_source: str | None
    match_confidence: float
    evidence: dict | None
    candidates: list[dict]


def _name_match_score(label: str, name: str) -> float:
    label_l = label.lower().strip()
    name_l = name.lower().strip()
    if not label_l or not name_l:
        return 0.0
    return max(
        fuzz.token_sort_ratio(label_l, name_l) / 100.0,
        fuzz.token_set_ratio(label_l, name_l) / 100.0,
        fuzz.partial_ratio(label_l, name_l) / 100.0,
    )


def _best_name_match(label: str, directory: list[dict]) -> tuple[dict | None, float]:
    best_entry: dict | None = None
    best_score = 0.0
    for entry in directory:
        names = [
            entry.get("display_name") or "",
            entry.get("username") or "",
            entry.get("email") or "",
        ]
        for name in names:
            score = _name_match_score(label, name)
            if score > best_score:
                best_score = score
                best_entry = entry
    return best_entry, best_score


def _match_calendar_attendee(label: str, attendees: list[dict]) -> tuple[dict | None, float]:
    best: dict | None = None
    best_score = 0.0
    for attendee in attendees:
        name = attendee.get("display_name") or attendee.get("email") or ""
        if not name:
            continue
        score = _name_match_score(label, name)
        if score > best_score:
            best_score = score
            best = attendee
    return best, best_score


def _team_match(label: str, person: Person) -> float:
    scores = [_name_match_score(label, person.display_name)]
    aliases = person.transcript_aliases or []
    for alias in aliases:
        scores.append(_name_match_score(label, alias))
    return max(scores) if scores else 0.0


def _team_candidates(db: Session, label: str) -> list[dict]:
    candidates: list[dict] = []
    for person in people_repo.list_people(db):
        score = _team_match(label, person)
        if score >= 0.55:
            candidates.append(
                {
                    "person_id": str(person.id),
                    "display_name": person.display_name,
                    "email": person.email,
                    "score": score,
                }
            )
    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates[:8]


def resolve_speaker_labels(
    db: Session,
    transcript_labels: list[str],
    meeting_id: uuid.UUID | None,
    calendar_attendees: list[dict] | None = None,
) -> list[ResolvedAlias]:
    directory = fetch_discord_directory()
    attendees = calendar_attendees or []
    results: list[ResolvedAlias] = []

    for entry in directory:
        discord_user_id = entry.get("discord_user_id")
        if not discord_user_id:
            continue
        existing = people_repo.get_person_by_discord_id(db, discord_user_id)
        if existing is None:
            people_repo.create_person(
                db,
                display_name=entry.get("display_name") or entry.get("username") or "Unknown",
                email=entry.get("email"),
                discord_user_id=discord_user_id,
            )

    for label in sorted(set(transcript_labels)):
        if is_blocked_label(label):
            alias = people_repo.upsert_speaker_alias(
                db,
                transcript_label=label,
                meeting_id=meeting_id,
                person_id=None,
                resolution_status=ResolutionStatus.blocked,
                resolution_source="guest_or_phone",
                match_confidence=0.0,
                evidence={"reason": "blocked_label"},
            )
            results.append(
                ResolvedAlias(
                    transcript_label=label,
                    person_id=None,
                    resolution_status=ResolutionStatus.blocked,
                    resolution_source="guest_or_phone",
                    match_confidence=0.0,
                    evidence={"reason": "blocked_label"},
                    candidates=[],
                )
            )
            continue

        global_alias = people_repo.get_global_alias(db, label)
        if global_alias and global_alias.person_id:
            person_id = global_alias.person_id
            people_repo.upsert_speaker_alias(
                db,
                transcript_label=label,
                meeting_id=meeting_id,
                person_id=person_id,
                resolution_status=ResolutionStatus.auto,
                resolution_source="global_alias",
                match_confidence=1.0,
                evidence={"global_alias": True},
            )
            results.append(
                ResolvedAlias(
                    transcript_label=label,
                    person_id=str(person_id),
                    resolution_status=ResolutionStatus.auto,
                    resolution_source="global_alias",
                    match_confidence=1.0,
                    evidence={"global_alias": True},
                    candidates=[],
                )
            )
            continue

        discord_match, discord_score = _best_name_match(label, directory)
        cal_match, cal_score = _match_calendar_attendee(label, attendees)

        candidates = _team_candidates(db, label)

        person_id = None
        resolution_status = ResolutionStatus.unresolved
        resolution_source = None
        match_confidence = 0.0
        evidence: dict | None = None

        if candidates:
            best = candidates[0]
            best_score = best["score"]
            second_score = candidates[1]["score"] if len(candidates) > 1 else 0.0
            if best_score >= 0.88 or (best_score >= 0.82 and best_score - second_score >= 0.1):
                person_id = uuid.UUID(best["person_id"])
                resolution_status = ResolutionStatus.auto
                resolution_source = "team_roster"
                match_confidence = best_score
                evidence = {"matched_name": best["display_name"]}
            elif best_score >= 0.70:
                resolution_status = ResolutionStatus.ambiguous
                match_confidence = best_score
                resolution_source = "team_roster_fuzzy"
                evidence = {"top_candidate": best["display_name"]}

        email_match = False
        if discord_match and cal_match:
            discord_email = (discord_match.get("email") or "").lower()
            cal_email = (cal_match.get("email") or "").lower()
            email_match = bool(discord_email and cal_email and discord_email == cal_email)

        if person_id is None and email_match and discord_score >= 0.9 and cal_score >= 0.9:
            person = people_repo.get_person_by_email(db, discord_match["email"])
            if person is None:
                person = people_repo.create_person(
                    db,
                    display_name=discord_match.get("display_name") or label,
                    email=discord_match.get("email"),
                    discord_user_id=discord_match.get("discord_user_id"),
                )
            person_id = person.id
            resolution_status = ResolutionStatus.auto
            resolution_source = "calendar_email + discord_profile"
            match_confidence = min(1.0, (discord_score + cal_score) / 2)
            evidence = {
                "email": discord_match.get("email"),
                "discord_user_id": discord_match.get("discord_user_id"),
            }
        elif person_id is None and discord_score >= (0.85 if len(label.split()) >= 2 else 0.95):
            person = None
            if discord_match and discord_match.get("email"):
                person = people_repo.get_person_by_email(db, discord_match["email"])
            if person is None and discord_match:
                person = people_repo.create_person(
                    db,
                    display_name=discord_match.get("display_name") or label,
                    email=discord_match.get("email"),
                    discord_user_id=discord_match.get("discord_user_id"),
                )
            if person is not None:
                person_id = person.id
                resolution_status = ResolutionStatus.auto
                resolution_source = "discord_profile"
                match_confidence = discord_score
                evidence = {
                    "email": discord_match.get("email"),
                    "discord_user_id": discord_match.get("discord_user_id"),
                }
        elif person_id is None and (discord_score >= 0.75 or cal_score >= 0.75):
            if resolution_status != ResolutionStatus.ambiguous:
                resolution_status = ResolutionStatus.ambiguous
                match_confidence = max(discord_score, cal_score)
                resolution_source = "fuzzy_match"
                evidence = {"discord_score": discord_score, "cal_score": cal_score}

        if person_id is not None and resolution_status == ResolutionStatus.auto:
            people_repo.upsert_global_alias(db, label, person_id, resolution_source=resolution_source or "auto")

        people_repo.upsert_speaker_alias(
            db,
            transcript_label=label,
            meeting_id=meeting_id,
            person_id=person_id,
            resolution_status=resolution_status,
            resolution_source=resolution_source,
            match_confidence=match_confidence,
            evidence=evidence,
        )
        results.append(
            ResolvedAlias(
                transcript_label=label,
                person_id=str(person_id) if person_id else None,
                resolution_status=resolution_status,
                resolution_source=resolution_source,
                match_confidence=match_confidence,
                evidence=evidence,
                candidates=candidates[:5],
            )
        )

    return results


def match_transcript_label(db: Session, meeting_id: uuid.UUID, label: str) -> str:
    if not label:
        return label
    if people_repo.get_alias_for_label(db, meeting_id, label):
        return label

    aliases = people_repo.get_aliases_for_meeting(db, meeting_id)
    best_label = label
    best_score = 0.0
    for alias in aliases:
        score = _name_match_score(label, alias.transcript_label)
        if score > best_score:
            best_score = score
            best_label = alias.transcript_label
    if best_score >= 0.75:
        return best_label
    return label


def get_person_for_label(db: Session, meeting_id, label: str):
    resolved_label = match_transcript_label(db, meeting_id, label)
    alias = people_repo.get_alias_for_label(db, meeting_id, resolved_label)
    if alias and alias.person_id:
        return people_repo.get_person(db, alias.person_id)
    return None


def get_alias_for_owner_label(db: Session, meeting_id: uuid.UUID, label: str):
    resolved_label = match_transcript_label(db, meeting_id, label)
    return people_repo.get_alias_for_label(db, meeting_id, resolved_label)

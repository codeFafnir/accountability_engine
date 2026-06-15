from app.models.entities import CommitmentStatus, Person, ResolutionStatus, SpeakerAlias


def can_send_discord_message(
    owner: Person | None,
    alias: SpeakerAlias | None,
) -> tuple[bool, str | None]:
    if owner is None:
        return False, "no_owner"
    if owner.discord_user_id is None:
        return False, "no_discord_user_id"
    if alias is None:
        return False, "unresolved_speaker"
    if alias.resolution_status not in (ResolutionStatus.auto, ResolutionStatus.confirmed):
        return False, "unresolved_speaker"
    if alias.person_id != owner.id:
        return False, "speaker_mismatch"
    return True, None


def should_skip_followup(status: CommitmentStatus, disputed: bool, informal_filtered: bool) -> bool:
    if disputed or informal_filtered:
        return True
    if status in (CommitmentStatus.pending_identity, CommitmentStatus.completed, CommitmentStatus.withdrawn):
        return True
    return False

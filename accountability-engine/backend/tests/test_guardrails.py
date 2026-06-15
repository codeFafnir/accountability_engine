from datetime import datetime, timezone

import pytest

from app.models.entities import TranscriptSegment
from app.services.guardrails.citations import find_matching_segment, validate_citation_substring
from app.services.guardrails.escalation import compute_tone_level
from app.services.guardrails.sensitivity import is_blocked_label, is_informal_text
from app.services.guardrails.discord_gate import can_send_discord_message
from app.models.entities import Person, ResolutionStatus, SpeakerAlias


def _segment(text: str) -> TranscriptSegment:
    return TranscriptSegment(
        speaker_label="Jake Smith",
        text=text,
        start_ms=0,
        end_ms=1000,
        segment_index=0,
        meeting_id=__import__("uuid").uuid4(),
    )


def test_citation_substring():
    seg = _segment("I'll have the API spec to you by Friday.")
    assert validate_citation_substring(seg, "API spec to you by Friday")


def test_informal_filter():
    assert is_informal_text("lol maybe we could do it")


def test_blocked_guest_label():
    assert is_blocked_label("Guest User")


def test_escalation_levels():
    deadline = datetime(2026, 5, 23, tzinfo=timezone.utc)
    assert compute_tone_level(deadline, datetime(2026, 5, 22, tzinfo=timezone.utc)) == 1
    assert compute_tone_level(deadline, datetime(2026, 5, 23, tzinfo=timezone.utc)) == 2
    assert compute_tone_level(deadline, datetime(2026, 5, 28, tzinfo=timezone.utc)) == 4


def test_discord_gate_blocks_missing_discord_id():
    owner = Person(display_name="Jake", discord_user_id=None)
    alias = SpeakerAlias(
        transcript_label="Jake Smith",
        resolution_status=ResolutionStatus.auto,
        match_confidence=1.0,
    )
    allowed, reason = can_send_discord_message(owner, alias)
    assert not allowed
    assert reason == "no_discord_user_id"

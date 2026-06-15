import re
from dataclasses import dataclass


TIMESTAMP_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})\.(\d{3})"
)
SPEAKER_RE = re.compile(r"^([^:]+):\s*(.+)$", re.DOTALL)


@dataclass(frozen=True)
class ParsedSegment:
    speaker_label: str
    text: str
    start_ms: int
    end_ms: int
    segment_index: int


@dataclass(frozen=True)
class VttValidation:
    speaker_cue_ratio: float
    valid: bool


@dataclass(frozen=True)
class VttParseResult:
    segments: list[ParsedSegment]
    validation: VttValidation


def _timestamp_to_ms(hours: str, minutes: str, seconds: str, millis: str) -> int:
    return (
        int(hours) * 3_600_000
        + int(minutes) * 60_000
        + int(seconds) * 1_000
        + int(millis)
    )


def parse_zoom_vtt(raw: bytes) -> VttParseResult:
    text = raw.decode("utf-8-sig").strip()
    if not text.upper().startswith("WEBVTT"):
        raise ValueError("Invalid VTT: missing WEBVTT header")

    blocks = re.split(r"\n\s*\n", text)
    segments: list[ParsedSegment] = []
    speaker_cue_count = 0
    segment_index = 0

    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        if lines[0].upper().startswith("WEBVTT") or lines[0].startswith("NOTE"):
            continue

        ts_idx = 0
        if not TIMESTAMP_RE.match(lines[0]) and len(lines) > 1:
            ts_idx = 1
        if ts_idx >= len(lines):
            continue

        ts_match = TIMESTAMP_RE.match(lines[ts_idx])
        if not ts_match:
            continue

        start_ms = _timestamp_to_ms(*ts_match.groups()[:4])
        end_ms = _timestamp_to_ms(*ts_match.groups()[4:])
        content_lines = lines[ts_idx + 1 :]
        if not content_lines:
            continue

        content = " ".join(content_lines)
        speaker_match = SPEAKER_RE.match(content)
        if speaker_match:
            speaker_cue_count += 1
            speaker_label = speaker_match.group(1).strip()
            segment_text = speaker_match.group(2).strip()
        else:
            speaker_label = "Unknown"
            segment_text = content

        segments.append(
            ParsedSegment(
                speaker_label=speaker_label,
                text=segment_text,
                start_ms=start_ms,
                end_ms=end_ms,
                segment_index=segment_index,
            )
        )
        segment_index += 1

    total = len(segments)
    ratio = speaker_cue_count / total if total else 0.0
    validation = VttValidation(speaker_cue_ratio=ratio, valid=ratio >= 0.8 and total > 0)

    return VttParseResult(segments=segments, validation=validation)


def segments_to_dicts(segments: list[ParsedSegment]) -> list[dict]:
    return [
        {
            "speaker_label": s.speaker_label,
            "text": s.text,
            "start_ms": s.start_ms,
            "end_ms": s.end_ms,
            "segment_index": s.segment_index,
        }
        for s in segments
    ]

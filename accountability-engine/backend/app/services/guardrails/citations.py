from app.models.entities import TranscriptSegment


def validate_citation_substring(segment: TranscriptSegment, quote: str) -> bool:
    normalized_quote = " ".join(quote.split())
    normalized_text = " ".join(segment.text.split())
    return normalized_quote in normalized_text


def find_matching_segment(
    segments: list[TranscriptSegment],
    quote: str,
    segment_index: int | None,
) -> TranscriptSegment | None:
    if segment_index is not None:
        for seg in segments:
            if seg.segment_index == segment_index and validate_citation_substring(seg, quote):
                return seg
    for seg in segments:
        if validate_citation_substring(seg, quote):
            return seg
    return None

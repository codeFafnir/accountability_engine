from pathlib import Path

import pytest

from app.services.zoom_vtt_parser import parse_zoom_vtt


FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_sample_vtt_speaker_ratio():
    raw = (FIXTURES / "sample.vtt").read_bytes()
    result = parse_zoom_vtt(raw)
    assert result.validation.valid
    assert result.validation.speaker_cue_ratio >= 0.8
    assert len(result.segments) == 4
    assert result.segments[0].speaker_label == "Jake Smith"
    assert "API spec" in result.segments[0].text


def test_reject_invalid_vtt():
    with pytest.raises(ValueError, match="WEBVTT"):
        parse_zoom_vtt(b"not a vtt file")

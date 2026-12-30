"""Tests for reading a lyrics answer in the short format."""

import json

from app.llm.transcription.lyrics.lyrics_stage import lyrics_answer_from_text
from app.llm.transcription.lyrics.short_lyrics_schema import short_lyrics_page_json_schema
from tests.unit.llm.transcription.strict_mode import strict_mode_problems


def test_syllables_are_read_with_their_notes_and_voices() -> None:
    measure = {
        "place": "2.1.3",
        "voices": [1, 2],
        "verse": 1,
        "syllables": ["1 Ge-", "3 -lübde,", "nonsense"],
    }

    answer = lyrics_answer_from_text(json.dumps({"measures": [measure]}), is_short=True)

    (read,) = answer.output.measures
    assert (read.system_number, read.staff_number, read.measure_number) == (2, 1, 3)
    assert read.voice_numbers == (1, 2)
    assert [(syllable.event_number, syllable.text) for syllable in read.syllables] == [
        (1, "Ge-"),
        (3, "-lübde,"),
    ]


def test_the_short_lyrics_schema_meets_openai_strict_mode_rules() -> None:
    assert strict_mode_problems(schema=dict(short_lyrics_page_json_schema())) == []

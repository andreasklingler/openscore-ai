"""Turn a lyrics answer in the short format into the words the rest of the app reads.

The strings are explained in prompt `lyrics/v2`. A part that cannot be understood is left out;
an answer with many such parts is rejected as a whole. Pure, without I/O.
"""

from pydantic import ValidationError

from app.llm.transcription.conversion.short_answer_conversion import (
    ReadablePartCounts,
    require_mostly_readable,
)
from app.llm.transcription.lyrics.lyrics_output_schema import (
    LyricsMeasureOutput,
    LyricsPageOutput,
    SyllableOutput,
)
from app.llm.transcription.lyrics.short_lyrics_schema import (
    ShortLyricsMeasureOutput,
    ShortLyricsPageOutput,
)
from app.llm.transcription.marks.short_marks_conversion import (
    UnreadablePartError,
    measure_place_from_text,
)


def lyrics_output_from_short_answer(answer: ShortLyricsPageOutput) -> LyricsPageOutput:
    """Turn a short lyrics answer into the lyrics output of schema 1.

    Raises:
        InvalidLlmOutputError: Too many parts of the answer cannot be understood.
    """
    measures: list[LyricsMeasureOutput] = []
    readable_count = 0
    unreadable_count = 0
    for short_measure in answer.measures:
        syllables: list[SyllableOutput] = []
        for syllable_text in short_measure.syllables:
            try:
                syllables.append(_syllable(syllable_text))
                readable_count += 1
            except (UnreadablePartError, ValidationError):
                unreadable_count += 1
        try:
            measures.append(_measure(short_measure=short_measure, syllables=tuple(syllables)))
        except (UnreadablePartError, ValidationError):
            unreadable_count += 1
    require_mostly_readable(
        ReadablePartCounts(readable=readable_count, unreadable=unreadable_count)
    )
    return LyricsPageOutput(measures=tuple(measures))


def _measure(
    *, short_measure: ShortLyricsMeasureOutput, syllables: tuple[SyllableOutput, ...]
) -> LyricsMeasureOutput:
    place = measure_place_from_text(short_measure.place)
    return LyricsMeasureOutput(
        system_number=place.system_number,
        staff_number=place.staff_number,
        measure_number=place.measure_number,
        voice_numbers=short_measure.voices,
        verse_number=short_measure.verse,
        syllables=syllables,
    )


def _syllable(text: str) -> SyllableOutput:
    """Read `EVENT SYLLABLE`, for example `3 Ge-`."""
    pieces = text.split(maxsplit=1)
    if len(pieces) != len(("event", "syllable")) or not pieces[0].isdigit():
        raise UnreadablePartError
    return SyllableOutput(event_number=int(pieces[0]), text=pieces[1])

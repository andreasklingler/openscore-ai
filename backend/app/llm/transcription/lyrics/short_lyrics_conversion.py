"""Turn a lyrics answer in the short format into the words the rest of the app reads.

The strings are explained in prompt `lyrics/v2`. A part that cannot be understood is left out;
an answer with many such parts is rejected as a whole. Pure, without I/O.
"""

from dataclasses import dataclass

from pydantic import ValidationError

from app.llm.calls.short_answer_parts import (
    ReadablePartCounts,
    UnreadablePartError,
    dropped_measure_counts,
    measure_place_from_text,
    read_parts,
    require_mostly_readable,
    total_part_counts,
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

_SYLLABLE_PIECE_COUNT = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReadMeasure:
    """One entry of an answer: nothing when it had to be left out."""

    measure: LyricsMeasureOutput | None
    counts: ReadablePartCounts


def lyrics_output_from_short_answer(answer: ShortLyricsPageOutput) -> LyricsPageOutput:
    """Turn a short lyrics answer into the lyrics output of schema 1.

    Raises:
        InvalidLlmOutputError: Too many parts of the answer cannot be understood.
    """
    read_measures = [_read_measure(short_measure) for short_measure in answer.measures]
    require_mostly_readable(total_part_counts(read.counts for read in read_measures))
    return LyricsPageOutput(
        measures=tuple(read.measure for read in read_measures if read.measure is not None)
    )


def _read_measure(short_measure: ShortLyricsMeasureOutput) -> _ReadMeasure:
    syllables = read_parts(texts=short_measure.syllables, read=_syllable)
    try:
        measure = _measure(short_measure=short_measure, syllables=syllables.parts)
    except (UnreadablePartError, ValidationError):
        return _ReadMeasure(measure=None, counts=dropped_measure_counts(syllables.counts))
    return _ReadMeasure(measure=measure, counts=syllables.counts)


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
    if len(pieces) != _SYLLABLE_PIECE_COUNT or not pieces[0].isdigit():
        raise UnreadablePartError
    return SyllableOutput(event_number=int(pieces[0]), text=pieces[1])

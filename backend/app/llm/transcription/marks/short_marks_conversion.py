"""Turn a marks answer in the short format into the marks the rest of the app reads.

The strings are explained in prompt `marks/v4`. A part that cannot be understood is left out; an
answer with many such parts is rejected as a whole. Pure, without I/O.
"""

import re
from dataclasses import dataclass

from pydantic import ValidationError

from app.domain.score.marks.closing_bar_line import ClosingBarLine
from app.domain.score.marks.jumps import JumpInstruction
from app.llm.calls.short_answer_parts import (
    ReadablePartCounts,
    ReadParts,
    UnreadablePartError,
    dropped_measure_counts,
    measure_place_from_text,
    read_parts,
    require_mostly_readable,
    total_part_counts,
)
from app.llm.transcription.marks.marks_output_schema import (
    MarksMeasureOutput,
    MarksPageOutput,
    MarksVoiceOutput,
)
from app.llm.transcription.marks.short_marks_schema import (
    ShortMarksMeasureOutput,
    ShortMarksPageOutput,
)
from app.llm.transcription.schemas.marked_output_schema import (
    ClefChangeOutput,
    DirectionOutput,
    DynamicOutput,
    EventMarkOutput,
    RehearsalMarkOutput,
    RepeatOutput,
    SignsOutput,
    TupletOutput,
    WordsOutput,
)

_MARKS_TOKEN = re.compile(r"([0-9]+):([a-z_+]+)")
_SINGLE_MARK_TOKEN = re.compile(r"([0-9]+):([a-z_]+)")
_TUPLET_TOKEN = re.compile(r"([0-9]+)-([0-9]+):([0-9]+)/([0-9]+)")
_ENDING_SIGN = re.compile(r"ending:([1-9][0-9]*)")
_SIGN_WORDS = frozenset(
    {"repeat_start", "repeat_end", "segno", "coda", "to_coda", "fine"}
    | set(ClosingBarLine)
    | set(JumpInstruction)
)
_DIRECTION_PIECE_COUNT = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReadMeasure:
    """One measure of an answer: nothing when it had to be left out."""

    measure: MarksMeasureOutput | None
    counts: ReadablePartCounts


@dataclass(frozen=True, slots=True, kw_only=True)
class _MeasureParts:
    """The understood strings of one measure, the voices in the order they were written."""

    voices: tuple[ReadParts[EventMarkOutput | TupletOutput], ...]
    directions: ReadParts[DirectionOutput]
    sign_words: ReadParts[str]


def marks_output_from_short_answer(answer: ShortMarksPageOutput) -> MarksPageOutput:
    """Turn a short marks answer into the marks output of schema 3.

    Raises:
        InvalidLlmOutputError: Too many parts of the answer cannot be understood.
    """
    read_measures = [_read_measure(short_measure) for short_measure in answer.measures]
    require_mostly_readable(total_part_counts(read.counts for read in read_measures))
    return MarksPageOutput(
        measures=tuple(read.measure for read in read_measures if read.measure is not None)
    )


def _read_measure(short_measure: ShortMarksMeasureOutput) -> _ReadMeasure:
    parts = _MeasureParts(
        voices=tuple(
            read_parts(texts=_single_tokens(voice_text), read=_mark_or_tuplet)
            for voice_text in short_measure.voices
        ),
        directions=read_parts(texts=short_measure.directions, read=_direction),
        sign_words=read_parts(texts=short_measure.signs.split(), read=_sign_word),
    )
    voice_counts = [voice.counts for voice in parts.voices]
    counts = total_part_counts([*voice_counts, parts.directions.counts, parts.sign_words.counts])
    try:
        measure = _measure(place_text=short_measure.place, parts=parts)
    except (UnreadablePartError, ValidationError):
        return _ReadMeasure(measure=None, counts=dropped_measure_counts(counts))
    return _ReadMeasure(measure=measure, counts=counts)


def _measure(*, place_text: str, parts: _MeasureParts) -> MarksMeasureOutput:
    place = measure_place_from_text(place_text)
    return MarksMeasureOutput(
        system_number=place.system_number,
        staff_number=place.staff_number,
        measure_number=place.measure_number,
        voices=_voices(parts.voices),
        directions=parts.directions.parts,
        repeat=_repeat(parts.sign_words.parts),
        signs=_signs(parts.sign_words.parts),
    )


def _voices(
    voice_reads: tuple[ReadParts[EventMarkOutput | TupletOutput], ...],
) -> tuple[MarksVoiceOutput, ...]:
    """Build each voice that has a mark or a tuplet; the first string is voice 1."""
    voices: list[MarksVoiceOutput] = []
    for voice_number, voice_read in enumerate(voice_reads, start=1):
        if voice_read.parts:
            voices.append(_voice(parts=voice_read.parts, voice_number=voice_number))
    return tuple(voices)


def _voice(
    *, parts: tuple[EventMarkOutput | TupletOutput, ...], voice_number: int
) -> MarksVoiceOutput:
    return MarksVoiceOutput(
        voice_number=voice_number,
        marks=tuple(part for part in parts if isinstance(part, EventMarkOutput)),
        tuplets=tuple(part for part in parts if isinstance(part, TupletOutput)),
    )


def _single_tokens(voice_text: str) -> list[str]:
    """Split a voice into one string per mark or tuplet: `3:a+b` becomes `3:a` and `3:b`."""
    single_tokens: list[str] = []
    for token in voice_text.split():
        single_tokens.extend(_one_token_per_mark(token))
    return single_tokens


def _one_token_per_mark(token: str) -> list[str]:
    marks_match = _MARKS_TOKEN.fullmatch(token)
    if marks_match is None:
        return [token]
    event_number, mark_names = marks_match.groups()
    return [f"{event_number}:{name}" for name in mark_names.split("+")]


def _mark_or_tuplet(token: str) -> EventMarkOutput | TupletOutput:
    """Read one mark such as `3:accent`, or one tuplet such as `1-3:3/2`."""
    tuplet_match = _TUPLET_TOKEN.fullmatch(token)
    if tuplet_match is not None:
        first, last, actual, normal = (int(number) for number in tuplet_match.groups())
        return TupletOutput(
            first_event_number=first,
            last_event_number=last,
            actual_notes=actual,
            normal_notes=normal,
        )
    mark_match = _SINGLE_MARK_TOKEN.fullmatch(token)
    if mark_match is None:
        raise UnreadablePartError
    event_number, mark_name = mark_match.groups()
    return EventMarkOutput.model_validate({"event_number": int(event_number), "mark": mark_name})


def _direction(text: str) -> DirectionOutput:
    """Read `EVENT KIND VALUE`, for example `1 dynamic mf`; words may hold spaces."""
    pieces = text.split(maxsplit=2)
    if len(pieces) != _DIRECTION_PIECE_COUNT or not pieces[0].isdigit():
        raise UnreadablePartError
    event_number, kind, value = int(pieces[0]), pieces[1], pieces[2]
    fields = {"kind": kind, "event_number": event_number}
    match kind:
        case "dynamic":
            return DynamicOutput.model_validate(fields | {"dynamic": value})
        case "words":
            return WordsOutput.model_validate(fields | {"text": value})
        case "rehearsal":
            return RehearsalMarkOutput.model_validate(fields | {"text": value})
        case "clef_change":
            return ClefChangeOutput.model_validate(fields | {"clef": value})
        case _:
            raise UnreadablePartError


def _sign_word(sign_word: str) -> str:
    """Return a sign the format knows, for example `segno` or `ending:2`."""
    if sign_word in _SIGN_WORDS or _ENDING_SIGN.fullmatch(sign_word):
        return sign_word
    raise UnreadablePartError


def _repeat(sign_words: tuple[str, ...]) -> RepeatOutput:
    ending_matches = (_ENDING_SIGN.fullmatch(sign_word) for sign_word in sign_words)
    return RepeatOutput.model_validate(
        {
            "starts_repeat": "repeat_start" in sign_words,
            "ends_repeat": "repeat_end" in sign_words,
            "ending_numbers": [int(match.group(1)) for match in ending_matches if match],
        }
    )


def _signs(sign_words: tuple[str, ...]) -> SignsOutput:
    closing_bar_line = next((word for word in sign_words if word in set(ClosingBarLine)), None)
    jump = next((word for word in sign_words if word in set(JumpInstruction)), None)
    return SignsOutput.model_validate(
        {
            "closing_bar_line": closing_bar_line,
            "has_segno": "segno" in sign_words,
            "starts_coda": "coda" in sign_words,
            "leaves_for_coda": "to_coda" in sign_words,
            "ends_at_fine": "fine" in sign_words,
            "jump": jump,
        }
    )

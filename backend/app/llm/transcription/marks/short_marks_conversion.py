"""Turn a marks answer in the short format into the marks the rest of the app reads.

The strings are explained in prompt `marks/v4`. A part that cannot be understood is left out; an
answer with many such parts is rejected as a whole. Pure, without I/O.
"""

import re
from dataclasses import dataclass, field

from pydantic import ValidationError

from app.domain.score.marks.closing_bar_line import ClosingBarLine
from app.domain.score.marks.jumps import JumpInstruction
from app.llm.transcription.conversion.short_answer_conversion import (
    ReadablePartCounts,
    require_mostly_readable,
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

_PLACE = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)")
_MARKS_TOKEN = re.compile(r"([0-9]+):([a-z_+]+)")
_TUPLET_TOKEN = re.compile(r"([0-9]+)-([0-9]+):([0-9]+)/([0-9]+)")
_ENDING_PREFIX = "ending:"
_SIGN_WORDS = frozenset(
    {"repeat_start", "repeat_end", "segno", "coda", "to_coda", "fine"}
    | set(ClosingBarLine)
    | set(JumpInstruction)
)


class UnreadablePartError(ValueError):
    """A part of a short answer that does not follow the format."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasurePlaceNumbers:
    """Where a measure is on the page, each number counted from 1."""

    system_number: int
    staff_number: int
    measure_number: int


@dataclass(slots=True)
class _PartTally:
    """How many parts of an answer were understood and how many were not."""

    readable: int = 0
    unreadable: int = 0


@dataclass(slots=True)
class _VoiceParts:
    marks: list[EventMarkOutput] = field(default_factory=list[EventMarkOutput])
    tuplets: list[TupletOutput] = field(default_factory=list[TupletOutput])


def measure_place_from_text(text: str) -> MeasurePlaceNumbers:
    """Read `system.staff.measure`, for example `1.2.3`."""
    match = _PLACE.fullmatch(text.strip())
    if match is None:
        raise UnreadablePartError
    system_number, staff_number, measure_number = (int(number) for number in match.groups())
    return MeasurePlaceNumbers(
        system_number=system_number, staff_number=staff_number, measure_number=measure_number
    )


def marks_output_from_short_answer(answer: ShortMarksPageOutput) -> MarksPageOutput:
    """Turn a short marks answer into the marks output of schema 3.

    Raises:
        InvalidLlmOutputError: Too many parts of the answer cannot be understood.
    """
    tally = _PartTally()
    measures: list[MarksMeasureOutput] = []
    for short_measure in answer.measures:
        try:
            measures.append(_measure(short_measure=short_measure, tally=tally))
        except (UnreadablePartError, ValidationError):
            tally.unreadable += 1
    require_mostly_readable(
        ReadablePartCounts(readable=tally.readable, unreadable=tally.unreadable)
    )
    return MarksPageOutput(measures=tuple(measures))


def _measure(*, short_measure: ShortMarksMeasureOutput, tally: _PartTally) -> MarksMeasureOutput:
    place = measure_place_from_text(short_measure.place)
    voices: list[MarksVoiceOutput] = []
    for voice_number, voice_text in enumerate(short_measure.voices, start=1):
        if voice_text.strip():
            voices.append(_voice(text=voice_text, voice_number=voice_number, tally=tally))
    directions: list[DirectionOutput] = []
    for direction_text in short_measure.directions:
        try:
            directions.append(_direction(direction_text))
            tally.readable += 1
        except (UnreadablePartError, ValidationError):
            tally.unreadable += 1
    words: list[str] = []
    for word in short_measure.signs.split():
        if word in _SIGN_WORDS or word.startswith(_ENDING_PREFIX):
            words.append(word)
            tally.readable += 1
        else:
            tally.unreadable += 1
    return MarksMeasureOutput(
        system_number=place.system_number,
        staff_number=place.staff_number,
        measure_number=place.measure_number,
        voices=tuple(voices),
        directions=tuple(directions),
        repeat=_repeat(words),
        signs=_signs(words),
    )


def _voice(*, text: str, voice_number: int, tally: _PartTally) -> MarksVoiceOutput:
    parts = _VoiceParts()
    for token in text.split():
        try:
            _add_token(token=token, parts=parts)
            tally.readable += 1
        except (UnreadablePartError, ValidationError):
            tally.unreadable += 1
    return MarksVoiceOutput(
        voice_number=voice_number, marks=tuple(parts.marks), tuplets=tuple(parts.tuplets)
    )


def _add_token(*, token: str, parts: _VoiceParts) -> None:
    """Add the marks of `3:accent+slur_start`, or the tuplet of `1-3:3/2`, to `parts`."""
    tuplet_match = _TUPLET_TOKEN.fullmatch(token)
    if tuplet_match is not None:
        first, last, actual, normal = (int(number) for number in tuplet_match.groups())
        tuplet = TupletOutput(
            first_event_number=first,
            last_event_number=last,
            actual_notes=actual,
            normal_notes=normal,
        )
        parts.tuplets.append(tuplet)
        return
    marks_match = _MARKS_TOKEN.fullmatch(token)
    if marks_match is None:
        raise UnreadablePartError
    event_number, mark_names = marks_match.groups()
    marks = [
        EventMarkOutput.model_validate({"event_number": int(event_number), "mark": name})
        for name in mark_names.split("+")
    ]
    parts.marks.extend(marks)


def _direction(text: str) -> DirectionOutput:
    """Read `EVENT KIND VALUE`, for example `1 dynamic mf`; words may hold spaces."""
    pieces = text.split(maxsplit=2)
    if len(pieces) != len(("event", "kind", "value")) or not pieces[0].isdigit():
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


def _repeat(words: list[str]) -> RepeatOutput:
    ending_texts = [
        word.removeprefix(_ENDING_PREFIX) for word in words if word.startswith(_ENDING_PREFIX)
    ]
    return RepeatOutput.model_validate(
        {
            "starts_repeat": "repeat_start" in words,
            "ends_repeat": "repeat_end" in words,
            "ending_numbers": ending_texts,
        }
    )


def _signs(words: list[str]) -> SignsOutput:
    closing_bar_line = next((word for word in words if word in set(ClosingBarLine)), None)
    jump = next((word for word in words if word in set(JumpInstruction)), None)
    return SignsOutput.model_validate(
        {
            "closing_bar_line": closing_bar_line,
            "has_segno": "segno" in words,
            "starts_coda": "coda" in words,
            "leaves_for_coda": "to_coda" in words,
            "ends_at_fine": "fine" in words,
            "jump": jump,
        }
    )

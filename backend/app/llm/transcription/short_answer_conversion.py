"""Turn an answer in the short format into the page output the rest of the app reads.

One event is `HEADS:LENGTH@x0,y0,x1,y1`, followed by `?` when unsure and by `|HEADS:LENGTH`
for each other reading (prompt `transcription/v6`). An event that cannot be understood is left
out and its measure is marked as doubtful, so the review shows the place; an answer with many
such events is rejected as a whole. Pure, without I/O.
"""

import logging
import re
from dataclasses import dataclass

from pydantic import ValidationError

from app.domain.score.duration import NoteValue
from app.llm.errors import InvalidLlmOutputError
from app.llm.transcription.output_schema import (
    BoundingBoxOutput,
    KeySignatureOutput,
    NoteAlternativeOutput,
    NoteOutput,
    RestAlternativeOutput,
    RestOutput,
    TimeSignatureOutput,
)
from app.llm.transcription.short_answer_schema import (
    BOX_NUMBER_COUNT,
    ShortMeasureOutput,
    ShortPageOutput,
    ShortStaffOutput,
)
from app.llm.transcription.voiced_output_schema import (
    ChordNoteOutput,
    ChordOutput,
    VoicedEventOutput,
    VoicedMeasureOutput,
    VoicedPageOutput,
    VoicedStaffOutput,
    VoiceOutput,
)

logger = logging.getLogger(__name__)

SURE_CONFIDENCE = 0.95
UNSURE_CONFIDENCE = 0.5
UNREADABLE_CONFIDENCE = 0.0
MAXIMUM_UNREADABLE_SHARE = 0.05
"""Above this share of events that cannot be understood, the answer is not used."""

MAXIMUM_VOICES = 2
PAGE_THOUSANDTHS = 1000
NOTE_VALUES_BY_CODE = {
    "1": NoteValue.WHOLE,
    "2": NoteValue.HALF,
    "4": NoteValue.QUARTER,
    "8": NoteValue.EIGHTH,
    "16": NoteValue.SIXTEENTH,
    "32": NoteValue.THIRTY_SECOND,
    "64": NoteValue.SIXTY_FOURTH,
}
_EVENT = re.compile(r"^([^:@]+):([0-9]+)(\.*)(?:@([0-9,]+))?$")
# The model sometimes writes a natural sign as `n`, which the plain letter already says.
_HEAD = re.compile(r"^([A-G])(##|#|bb|b|n)?([0-9])(~?)$")


@dataclass(frozen=True, slots=True, kw_only=True)
class _Head:
    pitch: str
    is_tied: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class _Reading:
    """What one `HEADS:LENGTH` says; no heads means a rest."""

    heads: tuple[_Head, ...]
    is_full_measure: bool
    note_value: NoteValue
    dots: int


@dataclass(frozen=True, slots=True, kw_only=True)
class _Event:
    """One event as written, with the box it was given or else the measure's."""

    reading: _Reading
    other_readings: tuple[_Reading, ...]
    box: BoundingBoxOutput
    confidence: float


class _UnreadableEventError(ValueError):
    """An event string that does not follow the format."""


def voiced_output_from_short_answer(answer: ShortPageOutput) -> VoicedPageOutput:
    """Turn a short answer into the page output of schema 4.

    Raises:
        InvalidLlmOutputError: A value is out of range, or too many events cannot be understood.
    """
    unreadable: list[str] = []
    try:
        staves = tuple(_staff(staff=staff, unreadable=unreadable) for staff in answer.staves)
        output = VoicedPageOutput(
            title=answer.title,
            composer=answer.composer,
            date_text=answer.date_text,
            staves=staves,
        )
    except ValidationError as error:
        # `from None`: the chained error would print sheet contents into logged tracebacks.
        message = f"The AI output did not fit the page schema ({error.error_count()} errors)."
        raise InvalidLlmOutputError(message=message) from None
    _require_mostly_readable(answer=answer, unreadable_count=len(unreadable))
    return output


def _require_mostly_readable(*, answer: ShortPageOutput, unreadable_count: int) -> None:
    if unreadable_count == 0:
        return
    event_count = sum(
        len(voice.split())
        for staff in answer.staves
        for measure in staff.measures
        for voice in measure.voices
    )
    logger.warning("AI output has %d unreadable events of %d", unreadable_count, event_count)
    if unreadable_count > event_count * MAXIMUM_UNREADABLE_SHARE:
        message = "Too many events of the AI output could not be understood."
        raise InvalidLlmOutputError(message=message)


def _staff(*, staff: ShortStaffOutput, unreadable: list[str]) -> VoicedStaffOutput:
    return VoicedStaffOutput(
        system_number=staff.system_number,
        staff_number=staff.staff_number,
        part_label=staff.part_label,
        measures=tuple(
            _measure(measure=measure, unreadable=unreadable) for measure in staff.measures
        ),
    )


def _measure(*, measure: ShortMeasureOutput, unreadable: list[str]) -> VoicedMeasureOutput:
    """Convert one measure; `unreadable` collects the events that are left out."""
    measure_box = _box_from_thousandths(measure.box)
    unreadable_before = len(unreadable)
    voices: list[VoiceOutput] = []
    for voice_number, voice_text in enumerate(measure.voices[:MAXIMUM_VOICES], start=1):
        events: list[VoicedEventOutput] = []
        for event_text in voice_text.split():
            try:
                event = _event_from_text(text=event_text, measure_box=measure_box)
                events.append(_event_output(event))
            except (_UnreadableEventError, ValidationError):
                unreadable.append(event_text)
        voices.append(
            VoiceOutput(
                voice_number=1 if voice_number == 1 else 2,
                stem_direction=None,
                events=tuple(events),
            )
        )
    lost_voices = len(measure.voices) > MAXIMUM_VOICES
    is_complete = len(unreadable) == unreadable_before and not lost_voices
    return VoicedMeasureOutput(
        printed_number=measure.printed_number,
        time_signature=_time_signature(measure.time_signature),
        key_signature=(
            None if measure.key_fifths is None else KeySignatureOutput(fifths=measure.key_fifths)
        ),
        clef=measure.clef,
        multi_measure_rest_count=_multi_measure_rest_count(measure.multi_measure_rest_count),
        box=measure_box,
        confidence=SURE_CONFIDENCE if is_complete else UNREADABLE_CONFIDENCE,
        voices=tuple(voices),
    )


def _multi_measure_rest_count(count: int | None) -> int | None:
    """A count of 1 is a plain measure."""
    return None if count == 1 else count


def _time_signature(text: str | None) -> TimeSignatureOutput | None:
    """Read `4/4`; anything else counts as not read."""
    if text is None:
        return None
    try:
        beats, beat_unit = (int(number) for number in text.split("/"))
        return TimeSignatureOutput.model_validate({"beats": beats, "beat_unit": beat_unit})
    except ValueError:
        return None


def _box_from_thousandths(numbers: list[int]) -> BoundingBoxOutput:
    """Order the corners and keep the box on the page, with a positive width and height."""
    x0, y0, x1, y1 = (min(max(number, 0), PAGE_THOUSANDTHS) for number in numbers)
    left, right = sorted((x0, x1))
    top, bottom = sorted((y0, y1))
    left, top = min(left, PAGE_THOUSANDTHS - 1), min(top, PAGE_THOUSANDTHS - 1)
    return BoundingBoxOutput(
        x0=left / PAGE_THOUSANDTHS,
        y0=top / PAGE_THOUSANDTHS,
        x1=max(right, left + 1) / PAGE_THOUSANDTHS,
        y1=max(bottom, top + 1) / PAGE_THOUSANDTHS,
    )


def _event_from_text(*, text: str, measure_box: BoundingBoxOutput) -> _Event:
    main_text, *other_texts = text.split("|")
    reading, box_numbers = _reading_and_box(main_text)
    other_readings = tuple(_reading_and_box(other)[0] for other in other_texts if other)
    is_unsure = "?" in text or len(other_readings) > 0
    box = measure_box
    if box_numbers is not None and len(box_numbers) == BOX_NUMBER_COUNT:
        box = _box_from_thousandths(box_numbers)
    return _Event(
        reading=reading,
        other_readings=other_readings,
        box=box,
        confidence=UNSURE_CONFIDENCE if is_unsure else SURE_CONFIDENCE,
    )


def _reading_and_box(text: str) -> tuple[_Reading, list[int] | None]:
    match = _EVENT.match(text.replace("?", ""))
    if match is None:
        raise _UnreadableEventError
    heads_text, length_code, dots, box_text = match.groups()
    note_value = NOTE_VALUES_BY_CODE.get(length_code)
    if note_value is None:
        raise _UnreadableEventError
    is_rest = heads_text in {"r", "R"}
    reading = _Reading(
        heads=() if is_rest else tuple(_head(head) for head in heads_text.split("+")),
        is_full_measure=heads_text == "R",
        note_value=note_value,
        dots=len(dots),
    )
    if box_text is None:
        return reading, None
    return reading, [int(number) for number in box_text.split(",") if number]


def _head(text: str) -> _Head:
    match = _HEAD.match(text)
    if match is None:
        raise _UnreadableEventError
    letter, accidental, octave, tie = match.groups()
    written_accidental = "" if accidental in {None, "n"} else accidental
    return _Head(pitch=f"{letter}{written_accidental}{octave}", is_tied=tie == "~")


def _event_output(event: _Event) -> VoicedEventOutput:
    reading = event.reading
    match reading.heads:
        case ():
            return RestOutput(
                kind="rest",
                note_value=reading.note_value,
                dots=reading.dots,
                is_full_measure=reading.is_full_measure,
                box=event.box,
                confidence=event.confidence,
                alternatives=_alternatives(event.other_readings),
            )
        case (head,):
            return NoteOutput(
                kind="note",
                pitch=head.pitch,
                note_value=reading.note_value,
                dots=reading.dots,
                tied_to_next=head.is_tied,
                box=event.box,
                confidence=event.confidence,
                alternatives=_alternatives(event.other_readings),
            )
        case heads:
            # The format gives one box and one certainty for the whole chord.
            return ChordOutput(
                kind="chord",
                note_value=reading.note_value,
                dots=reading.dots,
                notes=tuple(
                    ChordNoteOutput(
                        pitch=head.pitch,
                        tied_to_next=head.is_tied,
                        box=event.box,
                        confidence=event.confidence,
                        alternatives=(),
                    )
                    for head in heads
                ),
            )


def _alternatives(
    readings: tuple[_Reading, ...],
) -> tuple[NoteAlternativeOutput | RestAlternativeOutput, ...]:
    """The other readings of an event; other chords are left out."""
    alternatives: list[NoteAlternativeOutput | RestAlternativeOutput] = []
    for reading in readings:
        match reading.heads:
            case ():
                alternatives.append(
                    RestAlternativeOutput(
                        kind="rest",
                        note_value=reading.note_value,
                        dots=reading.dots,
                        is_full_measure=reading.is_full_measure,
                        confidence=UNSURE_CONFIDENCE,
                    )
                )
            case (head,):
                alternatives.append(
                    NoteAlternativeOutput(
                        kind="note",
                        pitch=head.pitch,
                        note_value=reading.note_value,
                        dots=reading.dots,
                        tied_to_next=head.is_tied,
                        confidence=UNSURE_CONFIDENCE,
                    )
                )
            case _:
                continue
    return tuple(alternatives)

"""Turn the validated AI output for one page into a `TranscribedPage`.

It lives in `llm/transcription/`, because it knows both the AI schema and the score model
(see conversion and assembly in docs/spec/modules/transcription.md). Pure, without I/O.

Element ids come from the page, not from the running measure index, so retrying one page never
changes the ids on other pages: `P1-pg3-m2-v1-e4` is part 1, page 3, second measure on that
page, voice 1, fourth event. A multi-measure rest counts as the number of measures it stands for,
because it becomes that many measures, each with one full-measure rest.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import assert_never

from app.domain.pages import PageMeasure, TranscribedPage
from app.domain.score.duration import Duration
from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.score.events import Event, Note, Rest
from app.domain.score.measure import FIRST_VOICE_NUMBER, Voice
from app.domain.score.pitch import Pitch, Step
from app.domain.score.provenance import (
    FIRST_PAGE_NUMBER,
    AlternativeReading,
    BoundingBox,
    NoteReading,
    Provenance,
    RestReading,
)
from app.domain.score.signatures import (
    FIRST_STAFF_NUMBER,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.validation import InvalidDomainValueError
from app.llm.transcription.output_schema import (
    PITCH_TEXT_PATTERN,
    AlternativeOutput,
    BoundingBoxOutput,
    EventOutput,
    MeasureOutput,
    NoteAlternativeOutput,
    NoteOutput,
    PageTranscriptionOutput,
    RestAlternativeOutput,
    RestOutput,
)

FIRST_NUMBER_ON_PAGE = 1
"""Measures on a page and events in a measure are counted from 1 in element ids."""

ALTERATIONS_BY_ACCIDENTAL: Mapping[str, int] = {"": 0, "#": 1, "##": 2, "b": -1, "bb": -2}
"""Semitones up or down for each accidental of `PITCH_TEXT_PATTERN`."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasureOnPage:
    """A measure's place in the sheet, which its id and the ids of its events are built from.

    Attributes:
        element_id: The measure's id, e.g. `P1-pg3-m2`.
        page_number: The page the measure is on, counted from 1.
        system_number: The system the measure is in, counted from 1; `None` where the page
            was read without systems (v1).
    """

    element_id: ElementId
    page_number: int
    system_number: int | None = None


CONVERSION_CHECK_PART_ID = element_id_from_text("P1")
"""The part id used only to check that an output converts; ids don't affect what converts."""


class UnconvertibleAiOutputError(ValueError):
    """The AI output matches the page schema, but the score model rejects what it says."""


def require_ai_output_converts(output: PageTranscriptionOutput) -> None:
    """Check that the output converts into a `TranscribedPage`, without keeping the page.

    The page schema mirrors the score model's rules, so this should always pass. It is checked
    anyway before an AI answer is used or stored: an answer the model rejects must count as
    invalid output (retried, never stored), or one bad answer would block its page for good.

    Raises:
        UnconvertibleAiOutputError: If the score model rejects the output. The message names
            only the error type, never the values, which are sheet contents.
    """
    try:
        transcribed_page_from_ai_output(
            output=output, page_number=FIRST_PAGE_NUMBER, part_id=CONVERSION_CHECK_PART_ID
        )
    except InvalidDomainValueError as error:
        message = f"the score model rejects the output ({type(error).__name__})"
        raise UnconvertibleAiOutputError(message) from None


def transcribed_page_from_ai_output(
    *, output: PageTranscriptionOutput, page_number: int, part_id: ElementId
) -> TranscribedPage:
    """Convert the AI output for one page into a `TranscribedPage`.

    Every event goes into voice 1 on staff 1, and the printed clef goes to staff 1: v1 reads
    one voice on one staff. A multi-measure rest becomes one measure per measure it stands for.

    Args:
        output: The validated AI output for the page.
        page_number: The page in the uploaded PDF, counted from 1.
        part_id: The id of the part the page belongs to, e.g. `P1`.

    Returns:
        The page with its measures in reading order.
    """
    measures: list[PageMeasure] = []
    measure_outputs = measure_outputs_with_multi_measure_rests_expanded(output)
    for measure_number, measure_output in enumerate(measure_outputs, start=FIRST_NUMBER_ON_PAGE):
        measure_id = element_id_from_text(f"{part_id}-pg{page_number}-m{measure_number}")
        measure_on_page = MeasureOnPage(element_id=measure_id, page_number=page_number)
        measure = page_measure_from_output(
            measure_output=measure_output, measure_on_page=measure_on_page
        )
        measures.append(measure)
    return TranscribedPage(page_number=page_number, measures=tuple(measures))


def measure_outputs_with_multi_measure_rests_expanded(
    output: PageTranscriptionOutput,
) -> tuple[MeasureOutput, ...]:
    """List the page's measures with every multi-measure rest turned into its measures.

    Args:
        output: The validated AI output for the page.

    Returns:
        The measures in reading order. None of them is a multi-measure rest any more.
    """
    expanded_measures: list[MeasureOutput] = []
    for measure_output in output.measures:
        expanded_measures.extend(measures_standing_for(measure_output=measure_output))
    return tuple(expanded_measures)


def measures_standing_for(*, measure_output: MeasureOutput) -> tuple[MeasureOutput, ...]:
    """Turn a multi-measure rest into the measures it stands for; keep any other measure.

    The first measure keeps the printed number, signatures and clef, because they are printed
    where the rest starts. Every measure keeps the rest's box, confidence and events.

    Args:
        measure_output: One measure as the AI read it.

    Returns:
        The measure itself, or one measure per measure the rest stands for.
    """
    rest_count = measure_output.multi_measure_rest_count
    if rest_count is None:
        return (measure_output,)
    first_measure = MeasureOutput(
        printed_number=measure_output.printed_number,
        time_signature=measure_output.time_signature,
        key_signature=measure_output.key_signature,
        clef=measure_output.clef,
        multi_measure_rest_count=None,
        box=measure_output.box,
        confidence=measure_output.confidence,
        events=measure_output.events,
    )
    following_measure = MeasureOutput(
        printed_number=None,
        time_signature=None,
        key_signature=None,
        clef=None,
        multi_measure_rest_count=None,
        box=measure_output.box,
        confidence=measure_output.confidence,
        events=measure_output.events,
    )
    following_measures = (following_measure,) * (rest_count - 1)
    return (first_measure, *following_measures)


def page_measure_from_output(
    *, measure_output: MeasureOutput, measure_on_page: MeasureOnPage
) -> PageMeasure:
    """Convert one measure, with its signatures, clef and events."""
    events = events_from_output(measure_output=measure_output, measure_on_page=measure_on_page)
    voice = Voice(voice_number=FIRST_VOICE_NUMBER, staff_number=FIRST_STAFF_NUMBER, events=events)
    provenance = Provenance(
        page_number=measure_on_page.page_number,
        bounding_box=bounding_box_from_output(box=measure_output.box),
        confidence=measure_output.confidence,
        system_number=measure_on_page.system_number,
    )
    return PageMeasure(
        element_id=measure_on_page.element_id,
        printed_number=measure_output.printed_number,
        printed_time_signature=time_signature_from_output(measure_output=measure_output),
        printed_key_signature=key_signature_from_output(measure_output=measure_output),
        printed_clefs=printed_clefs_from_output(measure_output=measure_output),
        voices=(voice,),
        provenance=provenance,
    )


def events_from_output(
    *, measure_output: MeasureOutput, measure_on_page: MeasureOnPage
) -> tuple[Event, ...]:
    """Convert the events of one measure, giving each its id in voice 1."""
    events: list[Event] = []
    for event_number, event_output in enumerate(measure_output.events, start=FIRST_NUMBER_ON_PAGE):
        event_id = element_id_from_text(
            f"{measure_on_page.element_id}-v{FIRST_VOICE_NUMBER}-e{event_number}"
        )
        provenance = event_provenance_from_output(
            event_output=event_output, measure_on_page=measure_on_page
        )
        event = event_from_output(
            event_output=event_output, event_id=event_id, provenance=provenance
        )
        events.append(event)
    return tuple(events)


def event_from_output(
    *, event_output: EventOutput, event_id: ElementId, provenance: Provenance
) -> Event:
    """Convert one note or rest."""
    match event_output:
        case NoteOutput():
            return Note(
                element_id=event_id,
                pitch=pitch_from_text(event_output.pitch),
                duration=Duration(note_value=event_output.note_value, dots=event_output.dots),
                tied_to_next=event_output.tied_to_next,
                provenance=provenance,
            )
        case RestOutput():
            return Rest(
                element_id=event_id,
                duration=Duration(note_value=event_output.note_value, dots=event_output.dots),
                is_full_measure=event_output.is_full_measure,
                provenance=provenance,
            )
        case _:
            assert_never(event_output)


def event_provenance_from_output(
    *, event_output: EventOutput, measure_on_page: MeasureOnPage
) -> Provenance:
    """Build an event's provenance: its box, confidence, alternative readings and place."""
    alternative_readings = tuple(
        alternative_reading_from_output(alternative_output=alternative_output)
        for alternative_output in event_output.alternatives
    )
    return Provenance(
        page_number=measure_on_page.page_number,
        bounding_box=bounding_box_from_output(box=event_output.box),
        confidence=event_output.confidence,
        alternative_readings=alternative_readings,
        system_number=measure_on_page.system_number,
    )


def alternative_reading_from_output(*, alternative_output: AlternativeOutput) -> AlternativeReading:
    """Convert one alternative reading of an event."""
    duration = Duration(note_value=alternative_output.note_value, dots=alternative_output.dots)
    match alternative_output:
        case NoteAlternativeOutput():
            note_reading = NoteReading(
                pitch=pitch_from_text(alternative_output.pitch),
                duration=duration,
                tied_to_next=alternative_output.tied_to_next,
            )
            return AlternativeReading(
                reading=note_reading, confidence=alternative_output.confidence
            )
        case RestAlternativeOutput():
            rest_reading = RestReading(
                duration=duration, is_full_measure=alternative_output.is_full_measure
            )
            return AlternativeReading(
                reading=rest_reading, confidence=alternative_output.confidence
            )
        case _:
            assert_never(alternative_output)


def pitch_from_text(pitch_text: str) -> Pitch:
    """Parse a sounding pitch like `F#4` or `Bb3`.

    Raises:
        ValueError: If the text does not match `PITCH_TEXT_PATTERN`. Validated output always
            matches, so this marks a programming error.
    """
    pitch_match = PITCH_TEXT_PATTERN.fullmatch(pitch_text)
    if pitch_match is None:
        message = f"Not a pitch like F#4: {pitch_text!r}"
        raise ValueError(message)
    letter, accidental, octave = pitch_match.groups(default="")
    return Pitch(
        step=Step(letter),
        alteration=ALTERATIONS_BY_ACCIDENTAL[accidental],
        octave=int(octave),
    )


def bounding_box_from_output(*, box: BoundingBoxOutput) -> BoundingBox:
    """Convert a box on the page."""
    return BoundingBox(x0=box.x0, y0=box.y0, x1=box.x1, y1=box.y1)


def time_signature_from_output(*, measure_output: MeasureOutput) -> TimeSignature | None:
    """Convert the time signature printed in the measure, if any."""
    if measure_output.time_signature is None:
        return None
    return TimeSignature(
        beats=measure_output.time_signature.beats,
        beat_unit=measure_output.time_signature.beat_unit,
    )


def key_signature_from_output(*, measure_output: MeasureOutput) -> KeySignature | None:
    """Convert the key signature printed in the measure, if any."""
    if measure_output.key_signature is None:
        return None
    return KeySignature(fifths=measure_output.key_signature.fifths)


def printed_clefs_from_output(*, measure_output: MeasureOutput) -> tuple[StaffClef, ...]:
    """Put the clef printed in the measure, if any, on staff 1."""
    if measure_output.clef is None:
        return ()
    return (StaffClef(staff_number=FIRST_STAFF_NUMBER, clef=measure_output.clef),)

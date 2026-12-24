"""Turn the AI output with marks (schema 7) into a `MultiStaffPage`.

The notes and rests are converted exactly as for schema 4 (`voiced_page_conversion.py`); this
module then puts the marks, tuplets and repeat signs on them. A mark or tuplet that fits nowhere
is dropped, so that one misplaced mark never loses a page. Pure, without I/O. See conversion in
docs/spec/modules/transcription.md.
"""

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import assert_never

from pydantic import ValidationError

from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.marks.directions import (
    MEASURE_START,
    ClefChange,
    Direction,
    DirectionPlace,
    DynamicMark,
    RehearsalMark,
    WordsMark,
)
from app.domain.score.marks.jumps import (
    JumpMarks,
)
from app.domain.score.marks.repeats import (
    ALLOWED_ENDING_NUMBERS,
    RepeatMarks,
)
from app.domain.score.marks.spanners import (
    SpannerEndKind,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    FIRST_VOICE_NUMBER,
    Voice,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.pages import (
    MultiStaffPage,
    PageMeasure,
    PageStaff,
    SpannerEnd,
)
from app.llm.calls.output_model import (
    printed_text_or_none,
)
from app.llm.transcription.conversion.page_conversion import (
    UnconvertibleAiOutputError,
    measures_standing_for,
)
from app.llm.transcription.conversion.tuplet_conversion import (
    events_with_tuplets,
)
from app.llm.transcription.conversion.voiced_page_conversion import (
    multi_staff_page_from_voiced_output,
)
from app.llm.transcription.schemas.marked_output_schema import (
    FIRST_EVENT_NUMBER,
    ClefChangeOutput,
    DirectionOutput,
    DynamicOutput,
    MarkedMeasureOutput,
    MarkedPageOutput,
    MarkedVoiceOutput,
    MarkKind,
    RehearsalMarkOutput,
    RepeatOutput,
    SignsOutput,
    WordsOutput,
)
from app.llm.transcription.schemas.staff_output_schema import (
    staff_outputs_by_system,
)
from app.llm.transcription.schemas.voiced_output_schema import (
    VoicedPageOutput,
)

_SLUR_ENDS = frozenset({SpannerEndKind.SLUR_START, SpannerEndKind.SLUR_END})
"""A slur joins notes, so these are dropped on a rest; a hairpin may start or end on one."""

_MARKS_ONLY_IN_SCHEMA_7 = {
    "staves": {
        "__all__": {
            "measures": {
                "__all__": {
                    "directions": True,
                    "repeat": True,
                    "signs": True,
                    "voices": {"__all__": {"marks", "tuplets"}},
                }
            }
        }
    }
}


def require_marked_output_converts(output: MarkedPageOutput) -> None:
    """Check that the output converts into a `MultiStaffPage`, without keeping the page.

    The page schema mirrors the score model's rules, so this should always pass. It is checked
    anyway before an AI answer is used or stored: an answer the model rejects must count as
    invalid output (retried, never stored), or one bad answer would block its page for good.

    Raises:
        UnconvertibleAiOutputError: If the score model rejects the output. The message names
            only the error type, never the values, which are sheet contents.
    """
    try:
        multi_staff_page_from_marked_output(output=output, page_number=FIRST_PAGE_NUMBER)
    except (InvalidDomainValueError, ValidationError) as error:
        message = f"the score model rejects the output ({type(error).__name__})"
        raise UnconvertibleAiOutputError(message) from None


def voiced_output_of(output: MarkedPageOutput) -> VoicedPageOutput:
    """The same reading without its marks, for what only looks at notes and staves."""
    return VoicedPageOutput.model_validate(output.model_dump(exclude=_MARKS_ONLY_IN_SCHEMA_7))


def multi_staff_page_from_marked_output(
    *, output: MarkedPageOutput, page_number: int
) -> MultiStaffPage:
    """Convert the AI output for one page, with its marks, into a `MultiStaffPage`.

    Args:
        output: The validated AI output for the page.
        page_number: The page in the uploaded PDF, counted from 1.

    Returns:
        The page of `multi_staff_page_from_voiced_output`, with articulations on its notes,
        tuplet ratios on its durations, directions and repeat marks in its measures and the ends
        of slurs and hairpins.
    """
    page = multi_staff_page_from_voiced_output(
        output=voiced_output_of(output), page_number=page_number
    )
    marked_systems = staff_outputs_by_system(staves=output.staves)
    systems = tuple(
        replace(
            system,
            staves=tuple(
                _staff_with_marks(staff=staff, measure_outputs=staff_output.measures)
                for staff, staff_output in zip(system.staves, staff_outputs, strict=True)
            ),
        )
        for system, staff_outputs in zip(page.systems, marked_systems, strict=True)
    )
    return replace(page, systems=systems)


def _staff_with_marks(
    *, staff: PageStaff, measure_outputs: tuple[MarkedMeasureOutput, ...]
) -> PageStaff:
    """Put the marks of each read measure on its page measure; padded measures have none."""
    expanded_outputs = [
        expanded_output
        for measure_output in measure_outputs
        for expanded_output in _outputs_standing_for(measure_output)
    ]
    read_count = len(expanded_outputs)
    marked_measures = tuple(
        _measure_with_marks(measure=measure, measure_output=measure_output)
        for measure, measure_output in zip(
            staff.measures[:read_count], expanded_outputs, strict=True
        )
    )
    return replace(staff, measures=(*marked_measures, *staff.measures[read_count:]))


def _outputs_standing_for(measure_output: MarkedMeasureOutput) -> list[MarkedMeasureOutput]:
    """Spread one read measure over the measures it stands for.

    A multi-measure rest's marks, segno and coda stand where the rest starts, so only its first
    measure has them. A repeat sign or bar line at its right, "Fine", "To Coda" and a D.C. or
    D.S. belong to its last, and an ending covers all.
    """
    outputs = measures_standing_for(measure_output=measure_output)
    return [
        _output_at_position(output=output, position=position, count=len(outputs))
        for position, output in enumerate(outputs)
    ]


def _output_at_position(
    *, output: MarkedMeasureOutput, position: int, count: int
) -> MarkedMeasureOutput:
    is_first = position == 0
    repeat = output.repeat.model_copy(
        update={
            "starts_repeat": output.repeat.starts_repeat and is_first,
            "ends_repeat": output.repeat.ends_repeat and position == count - 1,
        }
    )
    signs = _signs_at_position(signs=output.signs, is_first=is_first, is_last=position == count - 1)
    if is_first:
        return output.model_copy(update={"repeat": repeat, "signs": signs})
    unmarked_voices = tuple(
        voice.model_copy(update={"marks": (), "tuplets": ()}) for voice in output.voices
    )
    return output.model_copy(
        update={"directions": (), "voices": unmarked_voices, "repeat": repeat, "signs": signs}
    )


def _signs_at_position(*, signs: SignsOutput, is_first: bool, is_last: bool) -> SignsOutput:
    """Keep the signs of the measure's start on the first copy, those of its end on the last."""
    return SignsOutput(
        closing_bar_line=signs.closing_bar_line if is_last else None,
        has_segno=signs.has_segno and is_first,
        starts_coda=signs.starts_coda and is_first,
        leaves_for_coda=signs.leaves_for_coda and is_last,
        ends_at_fine=signs.ends_at_fine and is_last,
        jump=signs.jump if is_last else None,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _MarkedVoice:
    voice: Voice
    spanner_ends: tuple[SpannerEnd, ...]


def _measure_with_marks(
    *, measure: PageMeasure, measure_output: MarkedMeasureOutput
) -> PageMeasure:
    outputs_by_number = {voice.voice_number: voice for voice in measure_output.voices}
    marked_voices = [
        _voice_with_marks(voice=voice, voice_output=outputs_by_number.get(voice.voice_number))
        for voice in measure.voices
    ]
    marked_measure = replace(
        measure,
        voices=tuple(marked.voice for marked in marked_voices),
        spanner_ends=tuple(end for marked in marked_voices for end in marked.spanner_ends),
        repeat_marks=_repeat_marks_from_output(measure_output.repeat),
        closing_bar_line=measure_output.signs.closing_bar_line,
        jump_marks=jump_marks_of_signs(measure_output.signs),
    )
    # Directions are placed after the tuplets are on, which change when an event starts.
    directions = _directions_of_measure(
        directions=measure_output.directions, measure=marked_measure
    )
    return replace(marked_measure, directions=directions)


def jump_marks_of_signs(signs: SignsOutput) -> JumpMarks:
    """The jump signs of one measure as the score model holds them."""
    return JumpMarks(
        has_segno=signs.has_segno,
        starts_coda=signs.starts_coda,
        leaves_for_coda=signs.leaves_for_coda,
        ends_at_fine=signs.ends_at_fine,
        jump=signs.jump,
    )


def _repeat_marks_from_output(repeat: RepeatOutput) -> RepeatMarks:
    """Convert the repeat signs; an ending number that no score has is dropped."""
    ending_numbers = sorted(
        {number for number in repeat.ending_numbers if number in ALLOWED_ENDING_NUMBERS}
    )
    return RepeatMarks(
        starts_repeat=repeat.starts_repeat,
        ends_repeat=repeat.ends_repeat,
        ending_numbers=tuple(ending_numbers),
    )


def _voice_with_marks(*, voice: Voice, voice_output: MarkedVoiceOutput | None) -> _MarkedVoice:
    """Put the voice's marks on its events; a measure without voices has no output."""
    if voice_output is None:
        return _MarkedVoice(voice=voice, spanner_ends=())
    events: list[Event] = []
    spanner_ends: list[SpannerEnd] = []
    for event_index, event in enumerate(voice.events):
        articulations: list[Articulation] = []
        for event_mark in voice_output.marks:
            if event_mark.event_number != FIRST_EVENT_NUMBER + event_index:
                continue
            meaning = _meaning_of_mark(event_mark.mark)
            if isinstance(meaning, Articulation):
                articulations.append(meaning)
            else:
                if meaning in _SLUR_ENDS and isinstance(event, Rest):
                    continue
                spanner_end = SpannerEnd(
                    voice_number=voice.voice_number, event_index=event_index, kind=meaning
                )
                spanner_ends.append(spanner_end)
        events.append(_event_with_articulations(event=event, articulations=articulations))
    tupleted_events = events_with_tuplets(events=tuple(events), tuplets=voice_output.tuplets)
    return _MarkedVoice(
        voice=replace(voice, events=tupleted_events), spanner_ends=tuple(spanner_ends)
    )


def _meaning_of_mark(mark: MarkKind) -> Articulation | SpannerEndKind:
    match mark:
        case (
            MarkKind.ACCENT
            | MarkKind.STACCATO
            | MarkKind.TENUTO
            | MarkKind.MARCATO
            | MarkKind.FERMATA
            | MarkKind.BREATH_MARK
        ):
            return Articulation(mark.value)
        case (
            MarkKind.SLUR_START
            | MarkKind.SLUR_END
            | MarkKind.CRESCENDO_START
            | MarkKind.DIMINUENDO_START
            | MarkKind.HAIRPIN_END
        ):
            return SpannerEndKind(mark.value)
        case _:
            assert_never(mark)


def _event_with_articulations(*, event: Event, articulations: list[Articulation]) -> Event:
    """Put the marks on a note, or on every note of a chord. A rest only holds a fermata."""
    if not articulations:
        return event
    unique_articulations = tuple(dict.fromkeys(articulations))
    match event:
        case Note():
            return replace(event, articulations=unique_articulations)
        case Chord():
            notes = tuple(replace(note, articulations=unique_articulations) for note in event.notes)
            return Chord(notes=notes)
        case Rest():
            return replace(event, has_fermata=Articulation.FERMATA in unique_articulations)
        case _:
            assert_never(event)


def _directions_of_measure(
    *, directions: tuple[DirectionOutput, ...], measure: PageMeasure
) -> tuple[Direction, ...]:
    """Place each direction at the start of its event of voice 1."""
    first_voice_events: tuple[Event, ...] = next(
        (voice.events for voice in measure.voices if voice.voice_number == FIRST_VOICE_NUMBER), ()
    )
    converted: list[Direction] = []
    for direction_output in directions:
        offset = _offset_of_event(
            events=first_voice_events, event_number=direction_output.event_number
        )
        if offset is None:
            continue
        direction = _direction_from_output(
            direction_output=direction_output, place=DirectionPlace(offset=offset)
        )
        if direction is not None:
            converted.append(direction)
    return tuple(converted)


def _offset_of_event(*, events: tuple[Event, ...], event_number: int) -> Fraction | None:
    """When an event starts in its measure; the measure start in a measure without events.

    `None` for a number past the last event, which names no place.
    """
    if not events:
        return MEASURE_START
    if event_number > len(events):
        return None
    events_before = events[: event_number - FIRST_EVENT_NUMBER]
    return sum((event.duration.length() for event in events_before), start=MEASURE_START)


def _direction_from_output(
    *, direction_output: DirectionOutput, place: DirectionPlace
) -> Direction | None:
    """Convert one direction; `None` for blank words and a clef change at the measure start."""
    match direction_output:
        case DynamicOutput():
            return DynamicMark(place=place, dynamic=direction_output.dynamic)
        case WordsOutput():
            words = printed_text_or_none(direction_output.text)
            return None if words is None else WordsMark(place=place, text=words)
        case RehearsalMarkOutput():
            text = printed_text_or_none(direction_output.text)
            return None if text is None else RehearsalMark(place=place, text=text)
        case ClefChangeOutput():
            if place.offset == MEASURE_START:
                return None
            return ClefChange(place=place, clef=direction_output.clef)
        case _:
            assert_never(direction_output)

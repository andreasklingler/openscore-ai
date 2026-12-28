"""What a note, rest or chord says, without id and place, so two sources can be compared."""

from dataclasses import dataclass, replace

from app.domain.part_sheets.comparing.gap_alignment import AlignmentProblem, align_with_gaps
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import EventReading, NoteReading, RestReading
from app.domain.score.model.events import Chord, Event, Note, Rest, notes_of_event


@dataclass(frozen=True, slots=True, kw_only=True)
class EventContent:
    """What an event says, without id and place: what two sources are compared by."""

    readings: tuple[EventReading, ...]


def shifted_by_octaves(*, pitch: Pitch, octaves: int) -> Pitch:
    """The pitch some octaves higher or lower, kept within the valid octaves."""
    octave = min(max(pitch.octave + octaves, 0), 9)
    return replace(pitch, octave=octave)


def content_of_event(*, event: Event, octave_shift: int) -> EventContent:
    """What an event says, its notes moved by `octave_shift` octaves."""
    match event:
        case Rest():
            # A full-measure rest lasts the bar, whatever its written duration.
            duration = event.duration
            return EventContent(
                readings=(RestReading(duration=duration, is_full_measure=event.is_full_measure),)
            )
        case Note() | Chord():
            return EventContent(
                readings=tuple(
                    NoteReading(
                        pitch=shifted_by_octaves(pitch=note.pitch, octaves=octave_shift),
                        duration=note.duration,
                        tied_to_next=note.tied_to_next,
                    )
                    for note in notes_of_event(event)
                )
            )


def is_same_content(*, first: EventContent, second: EventContent) -> bool:
    """Whether two sources say the same; full-measure rests agree whatever their duration."""
    are_both_full_measure_rests = all(
        isinstance(reading, RestReading) and reading.is_full_measure
        for reading in (*first.readings, *second.readings)
    )
    return first == second or are_both_full_measure_rests


def event_alignment_problem(
    *, score_bar: tuple[EventContent, ...], sheet_bar: tuple[EventContent, ...]
) -> AlignmentProblem[EventContent]:
    """The notes and rests of two bars, to align them one with another."""

    def difference(first: EventContent, second: EventContent) -> float:
        return float(not is_same_content(first=first, second=second))

    return AlignmentProblem(first=score_bar, second=sheet_bar, difference=difference)


def share_of_differences(
    score_bar: tuple[EventContent, ...], sheet_bar: tuple[EventContent, ...]
) -> float:
    """How unlike two bars are: 0 when equal, 1 when nothing agrees."""
    if score_bar == sheet_bar:
        return 0.0
    longest = max(len(score_bar), len(sheet_bar))
    if longest == 0:
        return 0.0
    steps = align_with_gaps(event_alignment_problem(score_bar=score_bar, sheet_bar=sheet_bar))
    equal_count = 0
    for step in steps:
        if step.first_index is None or step.second_index is None:
            continue
        is_equal = is_same_content(
            first=score_bar[step.first_index], second=sheet_bar[step.second_index]
        )
        if is_equal:
            equal_count += 1
    return 1.0 - equal_count / longest


def first_element_id(event: Event) -> ElementId:
    """The id of a note or rest; of a chord, the id of its first note."""
    match event:
        case Note() | Rest():
            return event.element_id
        case Chord():
            return event.notes[0].element_id


def single_reading(content: EventContent) -> EventReading | None:
    """The reading of a note or rest; a chord has none a fix could use."""
    return content.readings[0] if len(content.readings) == 1 else None

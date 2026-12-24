"""What a part takes from one read staff: its voices, slur and hairpin ends and directions.

`voice_assembly` calls these for every staff of a part and merges the results into measures.
Pure domain code without I/O.
"""

from dataclasses import dataclass, replace
from typing import assert_never

from app.domain.parts.part_assignment import (
    AssignedVoice,
)
from app.domain.score.basics.element_id import (
    ElementId,
    event_id_on_voice_line,
)
from app.domain.score.marks.directions import (
    Direction,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.sheet.pages import (
    PageMeasure,
    SpannerEnd,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PartStaff:
    """A staff of a system that a part is written on.

    Attributes:
        measures: The staff's measures, one per column of the system.
        voices: The staff's voices that belong to the part.
        is_split: Whether the staff's other voice belongs to another part.
    """

    measures: tuple[PageMeasure, ...]
    voices: tuple[AssignedVoice, ...]
    is_split: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class _VoiceSource:
    """The read voice that one of the part's voices on a staff takes its events from."""

    read_voice: Voice
    assigned_voice: AssignedVoice


def _voice_sources(*, staff: PartStaff, measure: PageMeasure) -> list[_VoiceSource]:
    """Choose the read voice of each of the part's voices on one staff's measure.

    On a split staff, the only voice with events is sung by both parts.
    """
    sung_voices = [voice for voice in measure.voices if voice.events]
    voices_by_read_number = {voice.voice_number: voice for voice in measure.voices}
    sources: list[_VoiceSource] = []
    for assigned_voice in staff.voices:
        is_unison = staff.is_split and len(sung_voices) == 1
        read_voice = (
            sung_voices[0]
            if is_unison
            else voices_by_read_number.get(assigned_voice.read_voice_number)
        )
        if read_voice is not None:
            sources.append(_VoiceSource(read_voice=read_voice, assigned_voice=assigned_voice))
    return sources


def part_voices_of_staff(
    *, staff: PartStaff, measure: PageMeasure, part_id: ElementId
) -> list[Voice]:
    """Take the part's voices of one staff's measure, under the part's voice and staff numbers."""
    return [
        Voice(
            voice_number=source.assigned_voice.voice_number_in_part,
            staff_number=source.assigned_voice.staff_number_in_part,
            events=tuple(
                _event_on_voice_line(
                    event=event, part_id=part_id, assigned_voice=source.assigned_voice
                )
                for event in source.read_voice.events
            ),
        )
        for source in _voice_sources(staff=staff, measure=measure)
    ]


def part_spanner_ends_of_staff(*, staff: PartStaff, measure: PageMeasure) -> list[SpannerEnd]:
    """The slur and hairpin ends of the part's voices, under the part's voice numbers."""
    return [
        replace(spanner_end, voice_number=source.assigned_voice.voice_number_in_part)
        for source in _voice_sources(staff=staff, measure=measure)
        for spanner_end in measure.spanner_ends
        if spanner_end.voice_number == source.read_voice.voice_number
    ]


def direction_on_staff(*, direction: Direction, staff_number: int) -> Direction:
    """Move a direction of a read staff to the staff's number in the part."""
    place = replace(direction.place, staff_number=staff_number)
    return replace(direction, place=place)


def _event_on_voice_line(
    *, event: Event, part_id: ElementId, assigned_voice: AssignedVoice
) -> Event:
    """Give an event, or each note of a chord, the ids of the voice line it is written on."""
    voice_number = assigned_voice.voice_number_in_part
    match event:
        case Note() | Rest():
            event_id = event_id_on_voice_line(
                event_id=event.element_id, part_id=part_id, voice_number=voice_number
            )
            return replace(event, element_id=event_id)
        case Chord():
            notes = tuple(
                replace(
                    note,
                    element_id=event_id_on_voice_line(
                        event_id=note.element_id, part_id=part_id, voice_number=voice_number
                    ),
                )
                for note in event.notes
            )
            return Chord(notes=notes)
        case _:
            assert_never(event)

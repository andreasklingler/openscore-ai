"""Tell music21 where each tuplet starts and stops, so it draws one bracket per group."""

from collections.abc import Sequence
from typing import Literal

from music21 import chord as music21_chord
from music21 import duration as music21_duration
from music21 import note as music21_note

from app.domain.score.basics.duration import (
    NoteValue,
    TupletRatio,
)
from app.domain.score.model.events import (
    Event,
)
from app.domain.score.views.tuplet_groups import (
    TupletGroup,
    tuplet_groups,
)

MUSIC21_TYPE_BY_NOTE_VALUE: dict[NoteValue, str] = {
    NoteValue.WHOLE: "whole",
    NoteValue.HALF: "half",
    NoteValue.QUARTER: "quarter",
    NoteValue.EIGHTH: "eighth",
    NoteValue.SIXTEENTH: "16th",
    NoteValue.THIRTY_SECOND: "32nd",
    NoteValue.SIXTY_FOURTH: "64th",
}

type NotationEvent = music21_note.Note | music21_note.Rest | music21_chord.Chord
type BracketType = Literal["start", "stop", "startStop"]


def mark_tuplet_groups(
    *, notation_events: Sequence[NotationEvent], events: Sequence[Event]
) -> None:
    """Give the music21 objects of a voice their tuplets, with the start and stop of each.

    The unit and the bracket ends are set here, because music21 would otherwise guess the groups
    from an eighth-note unit and draw wrong brackets for other tuplets.
    """
    for group in tuplet_groups(events):
        for event_index in range(group.first_event_index, group.last_event_index + 1):
            music21_tuplet = _music21_tuplet(ratio=events[event_index].duration.tuplet, group=group)
            music21_tuplet.type = _bracket_type(group=group, event_index=event_index)
            written = notation_events[event_index].duration
            tuplet_duration = music21_duration.Duration(type=written.type, dots=written.dots)
            tuplet_duration.appendTuplet(music21_tuplet)
            notation_events[event_index].duration = tuplet_duration


def _music21_tuplet(*, ratio: TupletRatio | None, group: TupletGroup) -> music21_duration.Tuplet:
    if ratio is None:
        message = "a tuplet group holds only events with a ratio"
        raise ValueError(message)
    unit_type = MUSIC21_TYPE_BY_NOTE_VALUE[group.unit]
    return music21_duration.Tuplet(
        numberNotesActual=ratio.actual_notes,
        numberNotesNormal=ratio.normal_notes,
        durationActual=unit_type,
        durationNormal=unit_type,
    )


def _bracket_type(*, group: TupletGroup, event_index: int) -> BracketType | None:
    is_first = event_index == group.first_event_index
    is_last = event_index == group.last_event_index
    if is_first and is_last:
        return "startStop"
    if is_first:
        return "start"
    return "stop" if is_last else None

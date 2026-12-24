"""Where each tie starts and stops, as files write ties.

The model stores a tie once, on the note it leaves (`tied_to_next`). MusicXML marks both ends:
a start on that note and a stop on the note the tie leads to. A note in the middle of a chain
of ties gets both.
"""

from collections.abc import Mapping
from enum import StrEnum

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.model.events import (
    Note,
    notes_of_event,
)
from app.domain.score.model.score import (
    Part,
)
from app.domain.score.views.timed_events import (
    TimedEvent,
    TimedVoiceLine,
    timed_events,
)


class TieMark(StrEnum):
    """The tie marks a note carries."""

    START = "start"
    STOP = "stop"
    CONTINUE = "continue"
    """Both a stop (from the previous note) and a start (to the next note)."""


def tie_marks_of_part(part: Part) -> Mapping[ElementId, TieMark]:
    """Return the tie mark of every tied note in a part.

    A tie counts only where it leads to a note of the same pitch. A tie from the last note of a
    voice line, into a rest or into another pitch is left out, because a file cannot draw it as
    a tie. Rule checks report such ties.

    Args:
        part: The part to read.

    Returns:
        The tie mark per note id. Notes without a tie are missing.
    """
    tie_marks: dict[ElementId, TieMark] = {}
    for voice_line in timed_events(part):
        # Events come in time order, so a note's stop is recorded before its own start.
        for timed_event in _events_in_time_order(voice_line):
            next_timed_event = voice_line.next_event_after(timed_event)
            if next_timed_event is None:
                continue
            # A chord may hold one pitch twice, and each of its notes takes one tie at most.
            free_targets = list(notes_of_event(next_timed_event.event))
            for tied_from_note in notes_of_event(timed_event.event):
                tied_to_note = _note_the_tie_leads_to(
                    tied_from_note=tied_from_note, free_targets=free_targets
                )
                if tied_to_note is None:
                    continue
                free_targets.remove(tied_to_note)
                already_stops_tie = tie_marks.get(tied_from_note.element_id) == TieMark.STOP
                tie_marks[tied_from_note.element_id] = (
                    TieMark.CONTINUE if already_stops_tie else TieMark.START
                )
                tie_marks[tied_to_note.element_id] = TieMark.STOP
    return tie_marks


def _events_in_time_order(voice_line: TimedVoiceLine) -> list[TimedEvent]:
    return [
        timed_event
        for voice_in_measure in voice_line.measures
        for timed_event in voice_in_measure.events
    ]


def _note_the_tie_leads_to(*, tied_from_note: Note, free_targets: list[Note]) -> Note | None:
    """The first free note of the same pitch, if `tied_from_note` is tied to the next event."""
    if not tied_from_note.tied_to_next:
        return None
    for target in free_targets:
        if target.pitch == tied_from_note.pitch:
            return target
    return None

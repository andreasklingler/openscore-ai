"""Which notes a tie joins: a tie leads to the note of the same height that follows in its voice."""

from collections.abc import Iterator
from dataclasses import dataclass

from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.events import Note, notes_and_rests_of_event
from app.domain.score.model.score import Score
from app.domain.score.views.timed_events import TimedEvent, TimedVoiceLine, timed_events


@dataclass(frozen=True, slots=True, kw_only=True)
class TieLink:
    """A tie from one note to the next."""

    from_id: ElementId
    to_id: ElementId


def tie_links(voice_lines: tuple[TimedVoiceLine, ...]) -> Iterator[TieLink]:
    """Every tie of the voice lines that leads to a note."""
    for line in voice_lines:
        for voice in line.measures:
            for timed_event in voice.events:
                yield from _links_from(line=line, timed_event=timed_event)


def tied_with(*, links: tuple[TieLink, ...], element_id: ElementId) -> tuple[ElementId, ...]:
    """The other notes that the links join with this one, directly or over further notes."""
    chain_ids = [element_id]
    # The list grows while it is walked, until no tie leads further.
    for current_id in chain_ids:
        neighbour_ids = _neighbour_ids(links=links, element_id=current_id)
        chain_ids.extend(each for each in neighbour_ids if each not in chain_ids)
    return tuple(chain_ids[1:])


def ids_tied_into(*, score: Score, element_id: ElementId) -> tuple[ElementId, ...]:
    """The notes whose tie ends on this one."""
    return tuple(link.from_id for link in links_of_score(score) if link.to_id == element_id)


def links_of_score(score: Score) -> Iterator[TieLink]:
    """Every tie of the score that leads to a note."""
    for part in score.parts:
        yield from tie_links(timed_events(part))


def _neighbour_ids(*, links: tuple[TieLink, ...], element_id: ElementId) -> Iterator[ElementId]:
    for link in links:
        if link.from_id == element_id:
            yield link.to_id
        if link.to_id == element_id:
            yield link.from_id


def _links_from(*, line: TimedVoiceLine, timed_event: TimedEvent) -> Iterator[TieLink]:
    next_event = line.next_event_after(timed_event)
    if next_event is None:
        return
    tied_from = {
        (note.pitch.step, note.pitch.octave): note.element_id
        for note in notes_and_rests_of_event(timed_event.event)
        if isinstance(note, Note) and note.tied_to_next
    }
    for note in notes_and_rests_of_event(next_event.event):
        if not isinstance(note, Note):
            continue
        from_id = tied_from.get((note.pitch.step, note.pitch.octave))
        if from_id is not None:
            yield TieLink(from_id=from_id, to_id=note.element_id)

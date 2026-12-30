"""Build a new score with one event or measure replaced or removed."""

from dataclasses import dataclass, replace
from typing import assert_never

from app.domain.review.model.edits import AddChordNote
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import Provenance
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.events import Chord, Event, Note, Rest, notes_and_rests_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import (
    Part,
    Score,
    events_now_and_as_read,
    part_with_measures,
)


class StaleEditError(Exception):
    """An edit no longer fits the score: its target is gone or is a different kind of element.

    Happens when an accepted edit is applied again after a page was read again. The review
    service maps it to its own version conflict error; the domain does not know about HTTP.
    """


def score_without_event(*, score: Score, element_id: ElementId) -> Score:
    """Return the score with one note or rest removed from its voice."""
    new_parts = tuple(_part_without_event(part=part, element_id=element_id) for part in score.parts)
    return replace(score, parts=new_parts)


CONFIRMED_CONFIDENCE = 1.0
"""The confidence of an event the user confirmed by accepting a fix."""


def confirmed_provenance(old_provenance: Provenance) -> Provenance:
    """Keep where the event was read; drop the alternatives, which were for the old reading.

    `replace` on purpose: page, box, system number and origin (also `padded`) carry over.
    """
    return replace(old_provenance, confidence=CONFIRMED_CONFIDENCE, alternative_readings=())


def score_with_chord_note(*, score: Score, edit: AddChordNote) -> Score:
    """Return the score with a note added to one, which makes or widens its chord.

    Raises:
        StaleEditError: If there is no note to join.
    """
    new_score = replace(
        score, parts=tuple(_part_with_chord_note(part=part, edit=edit) for part in score.parts)
    )
    if new_score == score:
        message = f"no note with id {edit.element_id!r} in the score"
        raise StaleEditError(message)
    return new_score


def _part_with_chord_note(*, part: Part, edit: AddChordNote) -> Part:
    measures = tuple(
        _measure_with_chord_note(measure=measure, edit=edit) for measure in part.measures
    )
    return _part_with_new_measures(part=part, measures=measures)


def _measure_with_chord_note(*, measure: Measure, edit: AddChordNote) -> Measure:
    voices = tuple(_voice_with_chord_note(voice=voice, edit=edit) for voice in measure.voices)
    return _measure_with_voices(measure=measure, voices=voices)


def _voice_with_chord_note(*, voice: Voice, edit: AddChordNote) -> Voice:
    events = _events_with_chord_note(events=voice.events, edit=edit)
    events_as_read = None
    if voice.events_as_read is not None:
        events_as_read = _events_with_chord_note(events=voice.events_as_read, edit=edit)
    if events == voice.events and events_as_read == voice.events_as_read:
        return voice
    return replace(voice, events=events, events_as_read=events_as_read)


def _events_with_chord_note(*, events: tuple[Event, ...], edit: AddChordNote) -> tuple[Event, ...]:
    return tuple(_event_with_chord_note(event=event, edit=edit) for event in events)


def _event_with_chord_note(*, event: Event, edit: AddChordNote) -> Event:
    notes = [each for each in notes_and_rests_of_event(event) if isinstance(each, Note)]
    joined = next((note for note in notes if note.element_id == edit.element_id), None)
    if joined is None:
        return event
    # A chord sings the words any of its notes has, so the new one needs none of its own.
    added = replace(
        joined,
        element_id=edit.note_id,
        pitch=edit.pitch,
        tied_to_next=False,
        lyrics=(),
        provenance=confirmed_provenance(joined.provenance),
    )
    return Chord(notes=(*notes, added))


def score_without_chord_note(*, score: Score, element_id: ElementId) -> Score:
    """Return the score with one note taken out of its chord.

    Raises:
        StaleEditError: If no chord has the note.
    """
    if not any(_ids_staying_in_chord(part=part, element_id=element_id) for part in score.parts):
        message = f"no chord note with id {element_id!r} in the score"
        raise StaleEditError(message)
    parts = tuple(
        _part_without_chord_note(part=part, element_id=element_id) for part in score.parts
    )
    return replace(score, parts=parts)


def _part_without_chord_note(*, part: Part, element_id: ElementId) -> Part:
    staying_ids = _ids_staying_in_chord(part=part, element_id=element_id)
    if not staying_ids:
        return part
    moved_spanners = tuple(
        _spanner_moved(spanner=spanner, from_id=element_id, to_id=staying_ids[0])
        for spanner in part.spanners
    )
    measures = tuple(
        _measure_without_chord_note(measure=measure, element_id=element_id)
        for measure in part.measures
    )
    part_with_moved = replace(part, spanners=tuple(dict.fromkeys(moved_spanners)))
    return part_with_measures(part=part_with_moved, measures=measures)


def _ids_staying_in_chord(*, part: Part, element_id: ElementId) -> tuple[ElementId, ...]:
    for event in events_now_and_as_read(part.measures):
        ids = [element.element_id for element in notes_and_rests_of_event(event)]
        if element_id in ids:
            return tuple(each for each in ids if each != element_id)
    return ()


def _spanner_moved(*, spanner: Spanner, from_id: ElementId, to_id: ElementId) -> Spanner:
    start_id = to_id if spanner.start_element_id == from_id else spanner.start_element_id
    end_id = to_id if spanner.end_element_id == from_id else spanner.end_element_id
    return replace(spanner, start_element_id=start_id, end_element_id=end_id)


def _measure_without_chord_note(*, measure: Measure, element_id: ElementId) -> Measure:
    voices = tuple(
        _voice_without_chord_note(voice=voice, element_id=element_id) for voice in measure.voices
    )
    return _measure_with_voices(measure=measure, voices=voices)


def _voice_without_chord_note(*, voice: Voice, element_id: ElementId) -> Voice:
    events = tuple(
        _event_without_note(event=event, element_id=element_id) for event in voice.events
    )
    events_as_read = None
    if voice.events_as_read is not None:
        events_as_read = tuple(
            _event_without_note(event=event, element_id=element_id)
            for event in voice.events_as_read
        )
    if events == voice.events and events_as_read == voice.events_as_read:
        return voice
    return replace(voice, events=events, events_as_read=events_as_read)


def _event_without_note(*, event: Event, element_id: ElementId) -> Event:
    if not isinstance(event, Chord):
        return event
    notes = tuple(note for note in event.notes if note.element_id != element_id)
    if len(notes) == len(event.notes):
        return event
    removed = next(note for note in event.notes if note.element_id == element_id)
    if not any(note.lyrics for note in notes):
        # The words stay with the chord.
        notes = (replace(notes[0], lyrics=removed.lyrics), *notes[1:])
    return notes[0] if len(notes) == 1 else Chord(notes=notes)


def _part_without_event(*, part: Part, element_id: ElementId) -> Part:
    new_measures = tuple(
        _measure_without_event(measure=measure, element_id=element_id) for measure in part.measures
    )
    return _part_with_new_measures(part=part, measures=new_measures)


def _measure_without_event(*, measure: Measure, element_id: ElementId) -> Measure:
    new_voices = tuple(
        _voice_without_event(voice=voice, element_id=element_id) for voice in measure.voices
    )
    return _measure_with_voices(measure=measure, voices=new_voices)


def _voice_without_event(*, voice: Voice, element_id: ElementId) -> Voice:
    remaining_events = _events_without(events=voice.events, element_id=element_id)
    if len(remaining_events) == len(voice.events):
        return voice
    remaining_events_as_read = None
    if voice.events_as_read is not None:
        # It stays gone also after the automatic correction of the bar is undone.
        remaining_events_as_read = _events_without(
            events=voice.events_as_read, element_id=element_id
        )
    return replace(voice, events=remaining_events, events_as_read=remaining_events_as_read)


def _events_without(*, events: tuple[Event, ...], element_id: ElementId) -> tuple[Event, ...]:
    return tuple(
        event
        for event in events
        if element_id not in [element.element_id for element in notes_and_rests_of_event(event)]
    )


def score_with_element_replaced(*, score: Score, new_element: Note | Rest) -> Score:
    """Return the score with the note or rest of the same id replaced."""
    new_parts = tuple(
        _part_with_element_replaced(part=part, new_element=new_element) for part in score.parts
    )
    return replace(score, parts=new_parts)


def _part_with_element_replaced(*, part: Part, new_element: Note | Rest) -> Part:
    new_measures = tuple(
        _measure_with_element_replaced(measure=measure, new_element=new_element)
        for measure in part.measures
    )
    return _part_with_new_measures(part=part, measures=new_measures)


def _measure_with_element_replaced(*, measure: Measure, new_element: Note | Rest) -> Measure:
    new_voices = tuple(
        _voice_with_element_replaced(voice=voice, new_element=new_element)
        for voice in measure.voices
    )
    return _measure_with_voices(measure=measure, voices=new_voices)


def _voice_with_element_replaced(*, voice: Voice, new_element: Note | Rest) -> Voice:
    new_events = tuple(
        _event_with_element_replaced(event=event, new_element=new_element) for event in voice.events
    )
    if all(new is old for new, old in zip(new_events, voice.events, strict=True)):
        return voice
    new_events_as_read = None
    if voice.events_as_read is not None:
        # The change holds also after the automatic correction of the bar is undone.
        new_events_as_read = _events_as_read_with_change(voice=voice, new_element=new_element)
    return replace(voice, events=new_events, events_as_read=new_events_as_read)


def _events_as_read_with_change(*, voice: Voice, new_element: Note | Rest) -> tuple[Event, ...]:
    """What was read, with the same change: only what differs from the current element.

    The current element may hold a corrected duration, which restoring must not bring back.
    """
    events_as_read = voice.events_as_read or ()
    current = _element_with_id(events=voice.events, element_id=new_element.element_id)
    if current is None:
        return events_as_read
    change = _Change(current=current, new=new_element)
    return tuple(_event_as_read_with_change(event=event, change=change) for event in events_as_read)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Change:
    """A note or rest as it is, and as it shall be."""

    current: Note | Rest
    new: Note | Rest


def _event_as_read_with_change(*, event: Event, change: _Change) -> Event:
    read = _element_with_id(events=(event,), element_id=change.new.element_id)
    if read is None:
        return event
    changed_element = _only_the_change(read=read, change=change)
    return _event_with_element_replaced(event=event, new_element=changed_element)


def _element_with_id(*, events: tuple[Event, ...], element_id: ElementId) -> Note | Rest | None:
    for event in events:
        for element in notes_and_rests_of_event(event):
            if element.element_id == element_id:
                return element
    return None


def _only_the_change(*, read: Note | Rest, change: _Change) -> Note | Rest:
    """The new element, with the duration and tie as read where the change leaves them alone."""
    current, changed = change.current, change.new
    keeps_duration = change.new.duration == current.duration
    if keeps_duration:
        changed = replace(changed, duration=read.duration)
    if isinstance(changed, Note) and isinstance(current, Note) and isinstance(read, Note):
        keeps_tie = changed.tied_to_next == current.tied_to_next
        if keeps_tie:
            changed = replace(changed, tied_to_next=read.tied_to_next)
    return changed


def _event_with_element_replaced(*, event: Event, new_element: Note | Rest) -> Event:
    element_ids = [element.element_id for element in notes_and_rests_of_event(event)]
    if new_element.element_id not in element_ids:
        return event
    match event:
        case Note() | Rest():
            return new_element
        case Chord():
            return _chord_with_element_replaced(chord=event, new_element=new_element)
        case _:
            assert_never(event)


def _chord_with_element_replaced(*, chord: Chord, new_element: Note | Rest) -> Chord:
    """A chord has one duration, so the new note gives its duration to the other notes.

    A rest is rejected: replacing the whole chord would delete notes the fix does not name.
    """
    match new_element:
        case Rest():
            message = f"a rest cannot replace {new_element.element_id!r}, one note of a chord"
            raise StaleEditError(message)
        case Note():
            notes = tuple(
                new_element
                if note.element_id == new_element.element_id
                else replace(note, duration=new_element.duration)
                for note in chord.notes
            )
            return Chord(notes=notes)
        case _:
            assert_never(new_element)


def score_with_measure_replaced(*, score: Score, new_measure: Measure) -> Score:
    """Return the score with the measure of the same id replaced."""
    new_parts = tuple(
        _part_with_measure_replaced(part=part, new_measure=new_measure) for part in score.parts
    )
    return replace(score, parts=new_parts)


def _part_with_measure_replaced(*, part: Part, new_measure: Measure) -> Part:
    new_measures = tuple(
        new_measure if measure.element_id == new_measure.element_id else measure
        for measure in part.measures
    )
    return _part_with_new_measures(part=part, measures=new_measures)


def _part_with_new_measures(*, part: Part, measures: tuple[Measure, ...]) -> Part:
    """The part with these measures, or the part itself if each of them is the old one."""
    if all(new is old for new, old in zip(measures, part.measures, strict=True)):
        return part
    return part_with_measures(part=part, measures=measures)


def _measure_with_voices(*, measure: Measure, voices: tuple[Voice, ...]) -> Measure:
    """The measure with these voices, or the measure itself if each of them is the old one."""
    if all(new is old for new, old in zip(voices, measure.voices, strict=True)):
        return measure
    return replace(measure, voices=voices)

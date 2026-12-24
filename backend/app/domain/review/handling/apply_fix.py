"""Apply a suggested fix to a score, giving a new score.

Each edit takes three steps: find its target by element id, build the changed element, and
rebuild the score with the changed element in place of the old one. The score is immutable, so
the old version stays as it was.
"""

from collections.abc import Iterator
from dataclasses import replace
from itertools import chain
from typing import assert_never

from app.domain.review.model.edits import (
    AppendRest,
    InsertEvent,
    KeepAsRead,
    RemoveEvent,
    RemoveTie,
    ReplaceEvent,
    RestoreReadEvents,
    ScoreEdit,
    SetLyrics,
    SetPrintedClef,
    SetPrintedKeySignature,
)
from app.domain.review.model.issues import (
    SuggestedFix,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    EventReading,
    NoteReading,
    Provenance,
    RestReading,
)
from app.domain.score.basics.signatures import (
    StaffClef,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.model.events import (
    Chord,
    Event,
    Note,
    Rest,
    notes_and_rests_of_event,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
    part_with_measures,
)

CONFIRMED_CONFIDENCE = 1.0
"""The confidence of an event the user confirmed by accepting a fix."""


class StaleEditError(Exception):
    """An edit no longer fits the score: its target is gone or is a different kind of element.

    Happens when an accepted edit is applied again after a page was read again. The review
    service maps it to its own version conflict error; the domain does not know about HTTP.
    """


def apply_suggested_fix(*, score: Score, fix: SuggestedFix) -> Score:
    """Apply all edits of a fix, in order, to a new score.

    Args:
        score: The score to change. It is not modified.
        fix: The fix to apply.

    Returns:
        A new score with every edit applied.

    Raises:
        StaleEditError: If an edit's target no longer exists or no longer fits the edit.
    """
    edited_score = score
    for edit in fix.edits:
        edited_score = apply_score_edit(score=edited_score, edit=edit)
    return edited_score


def apply_score_edit(*, score: Score, edit: ScoreEdit) -> Score:
    """Apply one edit to a new score.

    Args:
        score: The score to change. It is not modified.
        edit: The edit to apply.

    Returns:
        A new score with the edit applied.

    Raises:
        StaleEditError: If the edit's target no longer exists or no longer fits the edit.
    """
    match edit:
        case KeepAsRead():
            return score
        case ReplaceEvent():
            old_element = _find_note_or_rest(score=score, element_id=edit.element_id)
            new_element = _element_from_reading(old_element=old_element, reading=edit.replacement)
            return _score_with_element_replaced(score=score, new_element=new_element)
        case SetLyrics():
            old_element = _find_note_or_rest(score=score, element_id=edit.element_id)
            new_element = _element_with_lyrics(element=old_element, edit=edit)
            return _score_with_element_replaced(score=score, new_element=new_element)
        case RemoveTie():
            old_element = _find_note_or_rest(score=score, element_id=edit.element_id)
            new_element = _element_without_tie(old_element)
            return _score_with_element_replaced(score=score, new_element=new_element)
        case SetPrintedKeySignature():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = replace(old_measure, printed_key_signature=edit.key_signature)
            return _score_with_measure_replaced(score=score, new_measure=new_measure)
        case SetPrintedClef():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = _measure_with_printed_clef_set(measure=old_measure, edit=edit)
            return _score_with_measure_replaced(score=score, new_measure=new_measure)
        case AppendRest():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = _measure_with_rest_appended(score=score, measure=old_measure, edit=edit)
            return _score_with_measure_replaced(score=score, new_measure=new_measure)
        case RemoveEvent():
            _find_note_or_rest(score=score, element_id=edit.element_id)
            return _score_without_event(score=score, element_id=edit.element_id)
        case InsertEvent():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = _measure_with_event_inserted(score=score, measure=old_measure, edit=edit)
            return _score_with_measure_replaced(score=score, new_measure=new_measure)
        case RestoreReadEvents():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = _measure_with_read_events(measure=old_measure, edit=edit)
            return _score_with_measure_replaced(score=score, new_measure=new_measure)
        case _:
            assert_never(edit)


# Step 1: find the target.


def _find_note_or_rest(*, score: Score, element_id: ElementId) -> Note | Rest:
    for event in _all_events(score):
        for element in notes_and_rests_of_event(event):
            if element.element_id == element_id:
                return element
    message = f"no note or rest with id {element_id!r} in the score"
    raise StaleEditError(message)


def _find_measure(*, score: Score, element_id: ElementId) -> Measure:
    for measure in _all_measures(score):
        if measure.element_id == element_id:
            return measure
    message = f"no measure with id {element_id!r} in the score"
    raise StaleEditError(message)


def _all_measures(score: Score) -> Iterator[Measure]:
    for part in score.parts:
        yield from part.measures


def _all_events(score: Score) -> Iterator[Event]:
    for measure in _all_measures(score):
        for voice in measure.voices:
            yield from voice.events


# Step 2: build the changed element.


def _marks_to_keep(old_element: Note | Rest) -> tuple[tuple[Articulation, ...], bool]:
    """The marks a new note keeps, and whether a new rest keeps a fermata."""
    match old_element:
        case Note():
            return old_element.articulations, Articulation.FERMATA in old_element.articulations
        case Rest():
            fermata = (Articulation.FERMATA,) if old_element.has_fermata else ()
            return fermata, old_element.has_fermata
        case _:
            assert_never(old_element)


def _element_from_reading(*, old_element: Note | Rest, reading: EventReading) -> Note | Rest:
    """Keep the old id, page and box; the user confirmed it, so confidence is 1."""
    confirmed_provenance = _confirmed_provenance(old_element.provenance)
    # A reading holds no marks and no words, so a note that stays a note keeps its own. A
    # fermata can stand over a note or a rest, so it also stays when the one becomes the other.
    articulations, has_fermata = _marks_to_keep(old_element)
    match reading:
        case NoteReading():
            return Note(
                element_id=old_element.element_id,
                pitch=reading.pitch,
                duration=reading.duration,
                tied_to_next=reading.tied_to_next,
                articulations=articulations,
                lyrics=old_element.lyrics if isinstance(old_element, Note) else (),
                provenance=confirmed_provenance,
            )
        case RestReading():
            return Rest(
                element_id=old_element.element_id,
                duration=reading.duration,
                is_full_measure=reading.is_full_measure,
                has_fermata=has_fermata,
                provenance=confirmed_provenance,
            )
        case _:
            assert_never(reading)


def _confirmed_provenance(old_provenance: Provenance) -> Provenance:
    """Keep where the event was read; drop the alternatives, which were for the old reading.

    `replace` on purpose: page, box, system number and origin (also `padded`) carry over.
    """
    return replace(old_provenance, confidence=CONFIRMED_CONFIDENCE, alternative_readings=())


def _element_with_lyrics(*, element: Note | Rest, edit: SetLyrics) -> Note:
    match element:
        case Note():
            return replace(element, lyrics=edit.lyrics)
        case Rest():
            message = f"cannot put words on rest {element.element_id!r}"
            raise StaleEditError(message)
        case _:
            assert_never(element)


def _element_without_tie(element: Note | Rest) -> Note:
    match element:
        case Note():
            return replace(element, tied_to_next=False)
        case Rest():
            message = f"cannot remove a tie from rest {element.element_id!r}"
            raise StaleEditError(message)
        case _:
            assert_never(element)


def _measure_with_printed_clef_set(*, measure: Measure, edit: SetPrintedClef) -> Measure:
    """Replace or remove the clef printed on the edit's staff; other staves keep theirs."""
    clefs_on_other_staves = [
        staff_clef
        for staff_clef in measure.printed_clefs
        if staff_clef.staff_number != edit.staff_number
    ]
    new_clefs_on_this_staff: list[StaffClef] = []
    if edit.clef is not None:
        new_clefs_on_this_staff.append(StaffClef(staff_number=edit.staff_number, clef=edit.clef))
    new_printed_clefs = sorted(
        [*clefs_on_other_staves, *new_clefs_on_this_staff],
        key=lambda staff_clef: staff_clef.staff_number,
    )
    return replace(measure, printed_clefs=tuple(new_printed_clefs))


def _measure_with_rest_appended(*, score: Score, measure: Measure, edit: AppendRest) -> Measure:
    """The new rest has no place on the page of its own, so it takes the measure's."""
    _require_unused_id(score=score, element_id=edit.rest_id)
    rest = Rest(
        element_id=edit.rest_id,
        duration=edit.duration,
        provenance=_confirmed_provenance(measure.provenance),
    )
    voice = _voice_of_measure(measure=measure, voice_number=edit.voice_number)
    return _measure_with_voice(measure=measure, voice=replace(voice, events=(*voice.events, rest)))


def _measure_with_event_inserted(*, score: Score, measure: Measure, edit: InsertEvent) -> Measure:
    """Put the new event after the named one, also in the voice as read before correction."""
    _require_unused_id(score=score, element_id=edit.event_id)
    voice = _voice_of_measure(measure=measure, voice_number=edit.voice_number)
    event = _inserted_element(measure=measure, edit=edit)
    position = _position_after(events=voice.events, element_id=edit.previous_element_id)
    if position is None:
        message = f"voice {edit.voice_number} has no event {edit.previous_element_id!r}"
        raise StaleEditError(message)
    new_voice = replace(voice, events=(*voice.events[:position], event, *voice.events[position:]))
    if voice.events_as_read is not None:
        new_events_as_read = _events_as_read_with_insertion(
            voice=voice, event=event, events_before=voice.events[:position]
        )
        new_voice = replace(new_voice, events_as_read=new_events_as_read)
    return _measure_with_voice(measure=measure, voice=new_voice)


def _events_as_read_with_insertion(
    *, voice: Voice, event: Event, events_before: tuple[Event, ...]
) -> tuple[Event, ...]:
    """The voice as read with the new event too, so undoing a correction keeps it.

    It follows the closest event before it that was also read: a correction may have added
    the events in between.
    """
    events_as_read = voice.events_as_read or ()
    position = 0
    for previous in reversed(events_before):
        previous_id = notes_and_rests_of_event(previous)[0].element_id
        found = _position_after(events=events_as_read, element_id=previous_id)
        if found is not None:
            position = found
            break
    return (*events_as_read[:position], event, *events_as_read[position:])


def _require_unused_id(*, score: Score, element_id: ElementId) -> None:
    """Check the id also against what was read before a correction, which can be restored."""
    events_as_read = (
        event
        for measure in _all_measures(score)
        for voice in measure.voices
        for event in voice.events_as_read or ()
    )
    if any(
        element.element_id == element_id
        for event in chain(_all_events(score), events_as_read)
        for element in notes_and_rests_of_event(event)
    ):
        message = f"the score already has an element with id {element_id!r}"
        raise StaleEditError(message)


def _voice_of_measure(*, measure: Measure, voice_number: int) -> Voice:
    for voice in measure.voices:
        if voice.voice_number == voice_number:
            return voice
    message = f"measure {measure.element_id!r} has no voice {voice_number}"
    raise StaleEditError(message)


def _measure_with_voice(*, measure: Measure, voice: Voice) -> Measure:
    """The measure with `voice` in place of the voice of the same number."""
    new_voices = tuple(
        voice if old.voice_number == voice.voice_number else old for old in measure.voices
    )
    return replace(measure, voices=new_voices)


def _inserted_element(*, measure: Measure, edit: InsertEvent) -> Note | Rest:
    provenance = _confirmed_provenance(measure.provenance)
    match edit.content:
        case NoteReading():
            return Note(
                element_id=edit.event_id,
                pitch=edit.content.pitch,
                duration=edit.content.duration,
                tied_to_next=edit.content.tied_to_next,
                provenance=provenance,
            )
        case RestReading():
            return Rest(
                element_id=edit.event_id,
                duration=edit.content.duration,
                is_full_measure=edit.content.is_full_measure,
                provenance=provenance,
            )
        case _:
            assert_never(edit.content)


def _position_after(*, events: tuple[Event, ...], element_id: ElementId | None) -> int | None:
    """The index behind the event holding `element_id`; 0 for none, None if it is not there."""
    if element_id is None:
        return 0
    for index, event in enumerate(events):
        if element_id in [element.element_id for element in notes_and_rests_of_event(event)]:
            return index + 1
    return None


def _measure_with_read_events(*, measure: Measure, edit: RestoreReadEvents) -> Measure:
    new_voices: list[Voice] = []
    restored_count = 0
    for voice in measure.voices:
        if voice.voice_number == edit.voice_number and voice.events_as_read is not None:
            new_voices.append(replace(voice, events=voice.events_as_read, events_as_read=None))
            restored_count += 1
        else:
            new_voices.append(voice)
    if restored_count == 0:
        message = f"voice {edit.voice_number} of {measure.element_id!r} was not corrected"
        raise StaleEditError(message)
    return replace(measure, voices=tuple(new_voices))


def _score_without_event(*, score: Score, element_id: ElementId) -> Score:
    new_parts = tuple(_part_without_event(part=part, element_id=element_id) for part in score.parts)
    return replace(score, parts=new_parts)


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
    remaining_events = tuple(
        event
        for event in voice.events
        if element_id not in [element.element_id for element in notes_and_rests_of_event(event)]
    )
    if len(remaining_events) == len(voice.events):
        return voice
    return replace(voice, events=remaining_events)


# Step 3: rebuild the score with the changed element. Ids are unique, so at most one matches.
# Parts, measures and voices without a change are reused: rebuilding them all makes each edit
# of a long score slow.


def _score_with_element_replaced(*, score: Score, new_element: Note | Rest) -> Score:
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
    current_elements = {
        element.element_id: element
        for event in voice.events
        for element in notes_and_rests_of_event(event)
    }
    current = current_elements.get(new_element.element_id)
    new_events: list[Event] = []
    for event in events_as_read:
        for read in notes_and_rests_of_event(event):
            if read.element_id == new_element.element_id and current is not None:
                changed_element = _only_the_change(read=read, current=current, new=new_element)
                event = _event_with_element_replaced(event=event, new_element=changed_element)
        new_events.append(event)
    return tuple(new_events)


def _only_the_change(*, read: Note | Rest, current: Note | Rest, new: Note | Rest) -> Note | Rest:
    """The new element, with the duration and tie as read where the change leaves them alone."""
    changed = new
    if new.duration == current.duration:
        changed = replace(changed, duration=read.duration)
    if (
        isinstance(changed, Note)
        and isinstance(current, Note)
        and isinstance(read, Note)
        and changed.tied_to_next == current.tied_to_next
    ):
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


def _score_with_measure_replaced(*, score: Score, new_measure: Measure) -> Score:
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

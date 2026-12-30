"""Apply a suggested fix to a score, giving a new score.

Each edit takes three steps: find its target by element id, build the changed element, and
rebuild the score with the changed element in place of the old one. The score is immutable, so
the old version stays as it was.
"""

from collections.abc import Iterable, Iterator
from dataclasses import replace
from itertools import chain
from typing import assert_never

from app.domain.review.handling.element_changes import changed_element
from app.domain.review.handling.score_replacement import (
    StaleEditError,
    confirmed_provenance,
    score_with_chord_note,
    score_with_element_replaced,
    score_with_measure_replaced,
    score_without_chord_note,
    score_without_event,
)
from app.domain.review.handling.sign_changes import score_with_sign
from app.domain.review.model.edits.bar_edit_types import (
    InsertBar,
    RemoveBar,
    RestoreReadEvents,
    SetPrintedClef,
    SetPrintedKeySignature,
    SetVoice,
)
from app.domain.review.model.edits.note_edit_types import (
    AddChordNote,
    AppendRest,
    InsertEvent,
    KeepAsRead,
    RemoveChordNote,
    RemoveEvent,
    RemoveTie,
    ReplaceEvent,
)
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.edits.sign_edit_types import (
    MarkBesideNotes,
    SetArticulations,
    SetLyrics,
)
from app.domain.review.model.issues.review_issue import SuggestedFix
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import NoteReading, RestReading
from app.domain.score.basics.signatures import StaffClef
from app.domain.score.model.bar_structure import (
    NewBar,
    score_with_bar_inserted,
    score_with_bar_removed,
)
from app.domain.score.model.events import Event, Note, Rest, notes_and_rests_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Score
from app.domain.score.views.playback_order import bar_index_of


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
    if isinstance(edit, MarkBesideNotes):
        return score_with_sign(score=score, edit=edit)
    if isinstance(edit, InsertBar | RemoveBar):
        return _score_with_bars_changed(score=score, edit=edit)
    match edit:
        case KeepAsRead():
            return score
        case SetArticulations():
            return _score_with_articulations(score=score, edit=edit)
        case ReplaceEvent() | SetLyrics() | RemoveTie():
            old_element = _find_note_or_rest(score=score, element_id=edit.element_id)
            new_element = changed_element(element=old_element, edit=edit)
            return score_with_element_replaced(score=score, new_element=new_element)
        case SetPrintedKeySignature():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = replace(old_measure, printed_key_signature=edit.key_signature)
            return score_with_measure_replaced(score=score, new_measure=new_measure)
        case SetPrintedClef():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = _measure_with_printed_clef_set(measure=old_measure, edit=edit)
            return score_with_measure_replaced(score=score, new_measure=new_measure)
        case AppendRest():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = _measure_with_rest_appended(score=score, measure=old_measure, edit=edit)
            return score_with_measure_replaced(score=score, new_measure=new_measure)
        case RemoveEvent():
            _find_note_or_rest(score=score, element_id=edit.element_id)
            return score_without_event(score=score, element_id=edit.element_id)
        case AddChordNote() | RemoveChordNote():
            return _score_with_chord_changed(score=score, edit=edit)
        case InsertEvent():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = _measure_with_event_inserted(score=score, measure=old_measure, edit=edit)
            return score_with_measure_replaced(score=score, new_measure=new_measure)
        case RestoreReadEvents():
            return _score_with_read_events(score=score, edit=edit)
        case SetVoice():
            return _score_with_set_voice(score=score, edit=edit)
        case _:
            assert_never(edit)


def _score_with_articulations(*, score: Score, edit: SetArticulations) -> Score:
    """The marks of a chord are one, so every note of the chord gets them."""
    edited_score = score
    for element in _chord_of(score=score, element_id=edit.element_id):
        new_element = changed_element(element=element, edit=edit)
        edited_score = score_with_element_replaced(score=edited_score, new_element=new_element)
    return edited_score


# Step 1: find the target.


def _find_note_or_rest(*, score: Score, element_id: ElementId) -> Note | Rest:
    for element in _elements_of_events(_all_events(score)):
        if element.element_id == element_id:
            return element
    message = f"no note or rest with id {element_id!r} in the score"
    raise StaleEditError(message)


def _chord_of(*, score: Score, element_id: ElementId) -> tuple[Note | Rest, ...]:
    """The notes of the chord the element is in, or the element alone."""
    for event in _all_events(score):
        elements = notes_and_rests_of_event(event)
        if element_id in (element.element_id for element in elements):
            return elements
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
        provenance=confirmed_provenance(measure.provenance),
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


def _score_with_chord_changed(*, score: Score, edit: AddChordNote | RemoveChordNote) -> Score:
    if isinstance(edit, RemoveChordNote):
        return score_without_chord_note(score=score, element_id=edit.element_id)
    _require_unused_id(score=score, element_id=edit.note_id)
    return score_with_chord_note(score=score, edit=edit)


def _require_unused_id(*, score: Score, element_id: ElementId) -> None:
    """Check the id also against what was read before a correction, which can be restored."""
    events = chain(_all_events(score), _all_events_as_read(score))
    if any(element.element_id == element_id for element in _elements_of_events(events)):
        message = f"the score already has an element with id {element_id!r}"
        raise StaleEditError(message)


def _all_events_as_read(score: Score) -> Iterator[Event]:
    for measure in _all_measures(score):
        for voice in measure.voices:
            yield from voice.events_as_read or ()


def _elements_of_events(events: Iterable[Event]) -> Iterator[Note | Rest]:
    return chain.from_iterable(notes_and_rests_of_event(event) for event in events)


def _voice_of_measure(*, measure: Measure, voice_number: int) -> Voice:
    for voice in measure.voices:
        if voice.voice_number == voice_number:
            return voice
    message = f"measure {measure.element_id!r} has no voice {voice_number}"
    raise StaleEditError(message)


def _score_with_bars_changed(*, score: Score, edit: InsertBar | RemoveBar) -> Score:
    index = bar_index_of(score=score, measure_id=edit.element_id)
    if index is None:
        message = f"no measure with id {edit.element_id!r} in the score"
        raise StaleEditError(message)
    if isinstance(edit, RemoveBar):
        return score_with_bar_removed(score=score, index=index)
    new_index = index + 1 if edit.is_after else index
    new_bar = NewBar(index=new_index, neighbour_index=index, number=edit.bar_number)
    return score_with_bar_inserted(score=score, new_bar=new_bar)


def _score_with_set_voice(*, score: Score, edit: SetVoice) -> Score:
    """Only a voice the measure still has can be set."""
    measure = _find_measure(score=score, element_id=edit.element_id)
    _voice_of_measure(measure=measure, voice_number=edit.voice.voice_number)
    new_measure = _measure_with_voice(measure=measure, voice=edit.voice)
    return score_with_measure_replaced(score=score, new_measure=new_measure)


def _score_with_read_events(*, score: Score, edit: RestoreReadEvents) -> Score:
    measure = _find_measure(score=score, element_id=edit.element_id)
    new_measure = _measure_with_read_events(measure=measure, edit=edit)
    return score_with_measure_replaced(score=score, new_measure=new_measure)


def _measure_with_voice(*, measure: Measure, voice: Voice) -> Measure:
    """The measure with `voice` in place of the voice of the same number."""
    new_voices = tuple(
        voice if old.voice_number == voice.voice_number else old for old in measure.voices
    )
    return replace(measure, voices=new_voices)


def _inserted_element(*, measure: Measure, edit: InsertEvent) -> Note | Rest:
    provenance = confirmed_provenance(measure.provenance)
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
    """Only a voice that was corrected can go back to what was read."""
    voice = _voice_of_measure(measure=measure, voice_number=edit.voice_number)
    if voice.events_as_read is None:
        message = f"voice {edit.voice_number} of {measure.element_id!r} was not corrected"
        raise StaleEditError(message)
    restored = replace(voice, events=voice.events_as_read, events_as_read=None)
    return _measure_with_voice(measure=measure, voice=restored)


# Step 3: rebuild the score with the changed element. Ids are unique, so at most one matches.
# Parts, measures and voices without a change are reused: rebuilding them all makes each edit
# of a long score slow.

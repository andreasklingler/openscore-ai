"""Apply a suggested fix to a score, giving a new score.

Each edit takes three steps: find its target by element id, build the changed element, and
rebuild the score with the changed element in place of the old one. The score is immutable, so
the old version stays as it was.
"""

from collections.abc import Iterator
from dataclasses import replace
from typing import assert_never

from app.domain.review.edits import (
    RemoveTie,
    ReplaceEvent,
    ScoreEdit,
    SetPrintedClef,
    SetPrintedKeySignature,
)
from app.domain.review.issues import SuggestedFix
from app.domain.score.element_id import ElementId
from app.domain.score.events import Event, Note, Rest
from app.domain.score.measure import Measure, Voice
from app.domain.score.provenance import EventReading, NoteReading, Provenance, RestReading
from app.domain.score.score import Part, Score
from app.domain.score.signatures import StaffClef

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
        case ReplaceEvent():
            old_event = _find_event(score=score, element_id=edit.element_id)
            new_event = _event_from_reading(old_event=old_event, reading=edit.replacement)
            return _score_with_event_replaced(score=score, new_event=new_event)
        case RemoveTie():
            old_event = _find_event(score=score, element_id=edit.element_id)
            new_event = _event_without_tie(old_event)
            return _score_with_event_replaced(score=score, new_event=new_event)
        case SetPrintedKeySignature():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = replace(old_measure, printed_key_signature=edit.key_signature)
            return _score_with_measure_replaced(score=score, new_measure=new_measure)
        case SetPrintedClef():
            old_measure = _find_measure(score=score, element_id=edit.element_id)
            new_measure = _measure_with_printed_clef_set(measure=old_measure, edit=edit)
            return _score_with_measure_replaced(score=score, new_measure=new_measure)
        case _:
            assert_never(edit)


# Step 1: find the target.


def _find_event(*, score: Score, element_id: ElementId) -> Event:
    for event in _all_events(score):
        if event.element_id == element_id:
            return event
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


def _event_from_reading(*, old_event: Event, reading: EventReading) -> Event:
    """The new event keeps the old id, page and box; the user confirmed it, so confidence is 1."""
    confirmed_provenance = _confirmed_provenance(old_event.provenance)
    match reading:
        case NoteReading():
            return Note(
                element_id=old_event.element_id,
                pitch=reading.pitch,
                duration=reading.duration,
                tied_to_next=reading.tied_to_next,
                provenance=confirmed_provenance,
            )
        case RestReading():
            return Rest(
                element_id=old_event.element_id,
                duration=reading.duration,
                is_full_measure=reading.is_full_measure,
                provenance=confirmed_provenance,
            )
        case _:
            assert_never(reading)


def _confirmed_provenance(old_provenance: Provenance) -> Provenance:
    """Keep where the event was read; drop the alternatives, which were for the old reading.

    `replace` on purpose: page, box, system number and origin (also `padded`) carry over.
    """
    return replace(old_provenance, confidence=CONFIRMED_CONFIDENCE, alternative_readings=())


def _event_without_tie(event: Event) -> Event:
    match event:
        case Note():
            return replace(event, tied_to_next=False)
        case Rest():
            message = f"cannot remove a tie from rest {event.element_id!r}"
            raise StaleEditError(message)
        case _:
            assert_never(event)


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


# Step 3: rebuild the score with the changed element. Ids are unique, so at most one matches.


def _score_with_event_replaced(*, score: Score, new_event: Event) -> Score:
    new_parts = tuple(
        _part_with_event_replaced(part=part, new_event=new_event) for part in score.parts
    )
    return replace(score, parts=new_parts)


def _part_with_event_replaced(*, part: Part, new_event: Event) -> Part:
    new_measures = tuple(
        _measure_with_event_replaced(measure=measure, new_event=new_event)
        for measure in part.measures
    )
    return replace(part, measures=new_measures)


def _measure_with_event_replaced(*, measure: Measure, new_event: Event) -> Measure:
    new_voices = tuple(
        _voice_with_event_replaced(voice=voice, new_event=new_event) for voice in measure.voices
    )
    return replace(measure, voices=new_voices)


def _voice_with_event_replaced(*, voice: Voice, new_event: Event) -> Voice:
    new_events = tuple(
        new_event if event.element_id == new_event.element_id else event for event in voice.events
    )
    return replace(voice, events=new_events)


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
    return replace(part, measures=new_measures)

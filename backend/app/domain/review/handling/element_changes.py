"""Build the changed note or rest of an edit; the old one stays as it was."""

from dataclasses import replace
from typing import assert_never

from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.edits import RemoveTie, ReplaceEvent, SetArticulations, SetLyrics
from app.domain.score.basics.provenance import EventReading, NoteReading, Provenance, RestReading
from app.domain.score.marks.articulation import Articulation, can_stand_on_a_rest
from app.domain.score.model.events import Note, Rest

CONFIRMED_CONFIDENCE = 1.0
"""The confidence of an event the user confirmed by accepting a fix."""


def changed_element(
    *, element: Note | Rest, edit: ReplaceEvent | SetLyrics | SetArticulations | RemoveTie
) -> Note | Rest:
    """The note or rest as the edit leaves it."""
    match edit:
        case ReplaceEvent():
            return _element_from_reading(old_element=element, reading=edit.replacement)
        case SetLyrics():
            return _element_with_lyrics(element=element, edit=edit)
        case SetArticulations():
            return _element_with_articulations(element=element, edit=edit)
        case RemoveTie():
            return _element_without_tie(element)
        case _:
            assert_never(edit)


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
    provenance = confirmed_provenance(old_element.provenance)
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
                provenance=provenance,
            )
        case RestReading():
            return Rest(
                element_id=old_element.element_id,
                duration=reading.duration,
                is_full_measure=reading.is_full_measure,
                has_fermata=has_fermata,
                provenance=provenance,
            )
        case _:
            assert_never(reading)


def confirmed_provenance(old_provenance: Provenance) -> Provenance:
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


def _element_with_articulations(*, element: Note | Rest, edit: SetArticulations) -> Note | Rest:
    match element:
        case Note():
            return replace(element, articulations=edit.articulations)
        case Rest():
            if not can_stand_on_a_rest(edit.articulations):
                message = f"rest {element.element_id!r} takes only a fermata"
                raise StaleEditError(message)
            return replace(element, has_fermata=Articulation.FERMATA in edit.articulations)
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

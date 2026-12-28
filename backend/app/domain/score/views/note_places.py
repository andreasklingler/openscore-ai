"""Where each note and rest of a score is on the pages of the uploaded sheet."""

from collections.abc import Iterator
from dataclasses import dataclass

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import (
    MAIN_SOURCE_NUMBER,
    BoundingBox,
    ProvenanceOrigin,
)
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Score


@dataclass(frozen=True, slots=True, kw_only=True)
class NotePlace:
    """Where one note or rest was read.

    Attributes:
        element_id: The note or rest.
        page_number: The page of the full score it is on, counted from 1.
        bar_box: Where its bar of its part is on that page.
        note_box: Where the note or rest itself is on that page.
    """

    element_id: ElementId
    page_number: int
    bar_box: BoundingBox
    note_box: BoundingBox


def places_of_notes(score: Score) -> Iterator[NotePlace]:
    """A note or rest has a place only if it was read from the full score."""
    for part in score.parts:
        for measure in part.measures:
            yield from _places_in_measure(measure)


def _places_in_measure(measure: Measure) -> Iterator[NotePlace]:
    for note_or_rest in notes_and_rests_of_measure(measure):
        provenance = note_or_rest.provenance
        was_read = provenance.origin is ProvenanceOrigin.READ
        if was_read and provenance.source_number == MAIN_SOURCE_NUMBER:
            yield NotePlace(
                element_id=note_or_rest.element_id,
                page_number=provenance.page_number,
                bar_box=measure.provenance.bounding_box,
                note_box=provenance.bounding_box,
            )

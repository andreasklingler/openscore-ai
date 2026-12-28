"""Where each note and rest of a score is on the uploaded pages, and what it says.

A note or rest has a place only if it was read from the full score: one added to fill a bar, or
taken from a part sheet, is nowhere on the score pages.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Step
from app.domain.score.basics.provenance import (
    MAIN_SOURCE_NUMBER,
    BoundingBox,
    EventReading,
    NoteReading,
    ProvenanceOrigin,
    RestReading,
)
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.instruments.staff_position import alteration_in_key
from app.domain.score.model.events import Note, Rest
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Score


@dataclass(frozen=True, slots=True, kw_only=True)
class Accidental:
    """The alteration that holds for one note line of one octave."""

    step: Step
    octave: int
    alteration: int


@dataclass(frozen=True, slots=True, kw_only=True)
class NotePlace:
    """Where one note or rest is on a page of the uploaded sheet, and what it says.

    Attributes:
        element_id: The note or rest.
        page_number: The page of the sheet, counted from 1.
        bar_box: Its bar of its part on that page.
        note_box: The note or rest itself on that page.
        reading: What the note or rest says.
        key_alterations: What the key signature in force does to each step.
        accidentals_before: The alterations set earlier in the bar by the notes of its voice.
    """

    element_id: ElementId
    page_number: int
    bar_box: BoundingBox
    note_box: BoundingBox
    reading: EventReading
    key_alterations: Mapping[Step, int]
    accidentals_before: tuple[Accidental, ...]


def places_of_notes(score: Score) -> Iterator[NotePlace]:
    """A note or rest has a place only if it was read from the full score."""
    for part in score.parts:
        key_signature: KeySignature | None = None
        for measure in part.measures:
            key_signature = measure.printed_key_signature or key_signature
            yield from _places_in_measure(measure=measure, key_signature=key_signature)


def _places_in_measure(
    *, measure: Measure, key_signature: KeySignature | None
) -> Iterator[NotePlace]:
    key_alterations = {
        step: alteration_in_key(step=step, key_signature=key_signature) for step in Step
    }
    accidentals: dict[tuple[int, Step, int], int] = {}
    for voice in measure.voices:
        single_voice = Measure(
            element_id=measure.element_id,
            index=measure.index,
            voices=(voice,),
            provenance=measure.provenance,
        )
        for note_or_rest in notes_and_rests_of_measure(single_voice):
            provenance = note_or_rest.provenance
            was_read = provenance.origin is ProvenanceOrigin.READ
            if was_read and provenance.source_number == MAIN_SOURCE_NUMBER:
                yield NotePlace(
                    element_id=note_or_rest.element_id,
                    page_number=provenance.page_number,
                    bar_box=measure.provenance.bounding_box,
                    note_box=provenance.bounding_box,
                    reading=_reading_of(note_or_rest),
                    key_alterations=key_alterations,
                    accidentals_before=_accidentals_of_voice(
                        accidentals=accidentals, voice_number=voice.voice_number
                    ),
                )
            if isinstance(note_or_rest, Note):
                pitch = note_or_rest.pitch
                accidentals[(voice.voice_number, pitch.step, pitch.octave)] = pitch.alteration


def _accidentals_of_voice(
    *, accidentals: Mapping[tuple[int, Step, int], int], voice_number: int
) -> tuple[Accidental, ...]:
    return tuple(
        Accidental(step=step, octave=octave, alteration=alteration)
        for (number, step, octave), alteration in accidentals.items()
        if number == voice_number
    )


def _reading_of(element: Note | Rest) -> EventReading:
    if isinstance(element, Rest):
        return RestReading(duration=element.duration, is_full_measure=element.is_full_measure)
    return NoteReading(
        pitch=element.pitch, duration=element.duration, tied_to_next=element.tied_to_next
    )

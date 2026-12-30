"""The events of a voice: notes, rests and chords.

Every function that handles events uses an exhaustive `match` ending in `typing.assert_never`,
so pyright points at each place to update when a new event type joins the `Event` union.
"""

from dataclasses import dataclass
from itertools import chain
from typing import assert_never

from app.domain.score.basics.duration import Duration
from app.domain.score.basics.element_id import ElementId, require_valid_element_id
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import (
    AlternativeReading,
    EventReading,
    NoteReading,
    Provenance,
    RestReading,
)
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.lyrics import Lyric
from app.domain.shared.validation import require_at_least, require_one_value, require_unique

MINIMUM_NOTES_IN_A_CHORD = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class Note:
    """A single note.

    Attributes:
        element_id: Stable id, unique within the score.
        pitch: The written pitch.
        duration: The written duration.
        tied_to_next: Whether a tie leads to the next event of the same voice line, also across
            bar lines and page breaks.
        articulations: The marks on the note, each at most once.
        lyrics: The syllables sung on the note, at most one per verse.
        provenance: Where the note was read and how sure the AI was.
    """

    element_id: ElementId
    pitch: Pitch
    duration: Duration
    tied_to_next: bool = False
    articulations: tuple[Articulation, ...] = ()
    lyrics: tuple[Lyric, ...] = ()
    provenance: Provenance

    def __post_init__(self) -> None:
        """Check the element id format and that no mark or verse is listed twice."""
        require_valid_element_id(self.element_id)
        require_unique(field_name="articulations", values=self.articulations)
        verse_numbers = [lyric.verse_number for lyric in self.lyrics]
        require_unique(field_name="verse numbers of lyrics", values=verse_numbers)


@dataclass(frozen=True, slots=True, kw_only=True)
class Rest:
    """A rest.

    Attributes:
        element_id: Stable id, unique within the score.
        duration: The written duration.
        is_full_measure: Whether the rest fills the whole measure. Its length is then the
            measure's length, not its written duration (a whole rest in a 3/4 bar lasts 3/4).
        has_fermata: Whether a fermata stands over the rest. The other marks only go on notes.
        provenance: Where the rest was read and how sure the AI was.
    """

    element_id: ElementId
    duration: Duration
    is_full_measure: bool = False
    has_fermata: bool = False
    provenance: Provenance

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class Chord:
    """Several notes that start together on one stem and last equally long.

    A chord has no element id of its own, because MusicXML only carries ids on notes and
    measures: issues and fixes point at its notes.

    Attributes:
        notes: At least two notes, each with its own id, pitch, tie and provenance.
    """

    notes: tuple[Note, ...]

    def __post_init__(self) -> None:
        """Check the number of notes, their ids and that they share one duration."""
        require_at_least(
            field_name="number of notes in a chord",
            value=len(self.notes),
            minimum=MINIMUM_NOTES_IN_A_CHORD,
        )
        note_ids = [note.element_id for note in self.notes]
        require_unique(field_name="element ids of chord notes", values=note_ids)
        note_durations = [note.duration for note in self.notes]
        require_one_value(field_name="durations of chord notes", values=note_durations)

    @property
    def duration(self) -> Duration:
        """The written duration all notes of the chord share."""
        return self.notes[0].duration


type Event = Note | Rest | Chord
"""One event in a voice. New event types (grace notes) join this union."""


def notes_and_rests_of_event(event: Event) -> tuple[Note | Rest, ...]:
    """Return the parts of an event that have an element id and provenance of their own.

    Args:
        event: A note, rest or chord.

    Returns:
        The notes of a chord, else the note or rest itself.
    """
    match event:
        case Note() | Rest():
            return (event,)
        case Chord():
            return event.notes
        case _:
            assert_never(event)


def alternatives_that_can_replace(
    *, element: Note | Rest, event: Event
) -> tuple[AlternativeReading, ...]:
    """Return the alternative readings of a note or rest that a fix may offer.

    A rest can't replace one note of a chord: it would have to replace the whole chord and so
    delete notes the user was never asked about.

    Args:
        element: The note or rest.
        event: The event `element` belongs to: the element itself, or its chord.
    """
    alternatives = element.provenance.alternative_readings
    if not isinstance(event, Chord):
        return alternatives
    return tuple(
        alternative
        for alternative in alternatives
        if not isinstance(alternative.reading, RestReading)
    )


def notes_of_event(event: Event) -> tuple[Note, ...]:
    """Return the notes that sound in an event.

    Args:
        event: A note, rest or chord.

    Returns:
        The note itself, the notes of a chord, or nothing for a rest.
    """
    elements = notes_and_rests_of_event(event)
    return tuple(element for element in elements if isinstance(element, Note))


def reading_of(element: Note | Rest) -> EventReading:
    """Return what a note or rest says, without where it was read."""
    match element:
        case Note():
            return NoteReading(
                pitch=element.pitch,
                duration=element.duration,
                tied_to_next=element.tied_to_next,
            )
        case Rest():
            return RestReading(duration=element.duration, is_full_measure=element.is_full_measure)
        case _:
            assert_never(element)


def articulations_of(element: Note | Rest) -> tuple[Articulation, ...]:
    """The marks on a note or rest; a rest can only have a fermata."""
    match element:
        case Note():
            return element.articulations
        case Rest():
            return (Articulation.FERMATA,) if element.has_fermata else ()
        case _:
            assert_never(element)


def articulations_of_event(event: Event) -> tuple[Articulation, ...]:
    """The marks of an event; a chord has every mark one of its notes has, as it is drawn."""
    elements = notes_and_rests_of_event(event)
    return tuple(dict.fromkeys(chain.from_iterable(map(articulations_of, elements))))

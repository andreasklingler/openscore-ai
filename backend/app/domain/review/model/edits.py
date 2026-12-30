"""Score edits: the single changes a suggested fix is made of.

Each edit names its target by element id, so an accepted edit can be stored and applied again
after a page is read again (ids are stable). New fix kinds join the `ScoreEdit` union, and
pyright then points at every `match` that has to handle them.
"""

from dataclasses import dataclass
from typing import assert_never

from app.domain.score.basics.duration import Duration
from app.domain.score.basics.element_id import (
    ElementId,
    VoiceId,
    require_valid_element_id,
    voice_id_of_bar,
    voice_id_of_element,
)
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import EventReading
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER, Clef, KeySignature
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import DirectionPlace, Dynamic
from app.domain.score.marks.lyrics import Lyric
from app.domain.score.marks.spanners import SpannerKind
from app.domain.score.model.measure import FIRST_VOICE_NUMBER, Voice
from app.domain.shared.validation import require_at_least


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaceEvent:
    """Replace a note or rest with another reading, e.g. the best alternative reading.

    The new event keeps the target's element id (also from note to rest), its page and its box,
    and gets confidence 1.0, because the user confirmed it.

    Attributes:
        element_id: The note or rest to replace.
        replacement: The new content of the event.
    """

    element_id: ElementId
    replacement: EventReading

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class KeepAsRead:
    """Change nothing: accepting it undoes a change the app made only on display and export.

    Attributes:
        element_id: The element that stays as read.
    """

    element_id: ElementId

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetLyrics:
    """Put these words on a note, in place of the ones it has; none removes them.

    Attributes:
        element_id: The note.
        lyrics: The syllables of the note, at most one per verse.
    """

    element_id: ElementId
    lyrics: tuple[Lyric, ...]

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetArticulations:
    """Put these marks on a note, in place of the ones it has; of a rest, only a fermata.

    On one note of a chord they go on the whole chord.

    Attributes:
        element_id: The note or rest.
        articulations: The marks, each at most once.
    """

    element_id: ElementId
    articulations: tuple[Articulation, ...]

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDynamic:
    """Put a dynamic at a place of a bar, in place of one there; none removes it.

    The place is kept, not worked out again: the user saw it in a score that may hold the AI's
    changes, and a new reading of the page may time the note differently.

    Attributes:
        element_id: The note or rest at which the user set it.
        measure_id: The bar.
        place: The time and staff in the bar.
        dynamic: The mark.
    """

    element_id: ElementId
    measure_id: ElementId
    place: DirectionPlace
    dynamic: Dynamic | None

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.measure_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetSpanner:
    """Let a slur or hairpin start at a note or rest and end at another, or remove it.

    It replaces the one of this kind that starts there.

    Attributes:
        element_id: The note or rest where it starts.
        kind: Slur or hairpin.
        end_element_id: The note or rest where it ends; none removes it.
    """

    element_id: ElementId
    kind: SpannerKind
    end_element_id: ElementId | None

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        if self.end_element_id is not None:
            require_valid_element_id(self.end_element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveTie:
    """Remove the tie from a note to the next event.

    Attributes:
        element_id: The tied note.
    """

    element_id: ElementId

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetPrintedKeySignature:
    """Set or remove the key signature printed in a measure.

    Attributes:
        element_id: The measure.
        key_signature: The key signature to print, or `None` to remove the printed one, so the
            key signature in force before stays in force.
    """

    element_id: ElementId
    key_signature: KeySignature | None

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetPrintedClef:
    """Set or remove the clef printed on one staff of a measure.

    Attributes:
        element_id: The measure.
        staff_number: The staff within the part, counted from 1.
        clef: The clef to print, or `None` to remove the printed one, so the clef in force
            before stays in force.
    """

    element_id: ElementId
    staff_number: int = FIRST_STAFF_NUMBER
    clef: Clef | None

    def __post_init__(self) -> None:
        """Check the element id format and the staff number."""
        require_valid_element_id(self.element_id)
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AppendRest:
    """Add a rest at the end of one voice of a measure.

    Attributes:
        element_id: The measure.
        voice_number: The voice of the measure, counted from 1.
        rest_id: The new rest's id, not used by any element yet.
        duration: How long the rest is.
    """

    element_id: ElementId
    voice_number: int
    rest_id: ElementId
    duration: Duration

    def __post_init__(self) -> None:
        """Check the element id formats and the voice number."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.rest_id)
        require_at_least(
            field_name="voice_number", value=self.voice_number, minimum=FIRST_VOICE_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveEvent:
    """Remove a note or rest from its voice; naming one note of a chord removes the chord.

    Attributes:
        element_id: The note or rest.
    """

    element_id: ElementId

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveChordNote:
    """Take one note out of a chord; the other notes stay.

    A slur or hairpin at the note moves to one that stays.

    Attributes:
        element_id: The note of the chord.
    """

    element_id: ElementId

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class AddChordNote:
    """Add a note to sound with one: it has the other's length, words and marks, and no tie.

    Attributes:
        element_id: The note it joins.
        note_id: The id of the new note.
        pitch: The pitch of the new note.
    """

    element_id: ElementId
    note_id: ElementId
    pitch: Pitch

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.note_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class InsertEvent:
    """Add a note or rest inside one voice of a measure, e.g. one the reader missed.

    The new event gets confidence 1.0, because the user confirmed it, and takes the measure's
    page and box, as it has no place of its own.

    Attributes:
        element_id: The measure.
        voice_number: The voice of the measure, counted from 1.
        event_id: The new event's id, not used by any element yet.
        previous_element_id: The note or rest of the voice the new event follows, or `None` to
            put it first.
        content: The new note or rest.
    """

    element_id: ElementId
    voice_number: int
    event_id: ElementId
    previous_element_id: ElementId | None
    content: EventReading

    def __post_init__(self) -> None:
        """Check the element id formats and the voice number."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.event_id)
        if self.previous_element_id is not None:
            require_valid_element_id(self.previous_element_id)
        require_at_least(
            field_name="voice_number", value=self.voice_number, minimum=FIRST_VOICE_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RestoreReadEvents:
    """Undo the automatic correction of one voice: put back the notes and rests as read.

    Attributes:
        element_id: The measure.
        voice_number: The voice of the measure, counted from 1.
    """

    element_id: ElementId
    voice_number: int

    def __post_init__(self) -> None:
        """Check the element id format and the voice number."""
        require_valid_element_id(self.element_id)
        require_at_least(
            field_name="voice_number", value=self.voice_number, minimum=FIRST_VOICE_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SetVoice:
    """Make one voice of a measure what it was in an earlier version.

    Attributes:
        element_id: The measure.
        voice: The voice with its notes and rests; it replaces the one of the same number.
    """

    element_id: ElementId
    voice: Voice

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


MarkBesideNotes = SetDynamic | SetSpanner
"""Edits of signs that say nothing about a note: they claim nothing from the AI."""

type ScoreEdit = (
    ReplaceEvent
    | KeepAsRead
    | RemoveTie
    | SetLyrics
    | SetArticulations
    | SetDynamic
    | SetSpanner
    | SetPrintedKeySignature
    | SetPrintedClef
    | AppendRest
    | RemoveEvent
    | RemoveChordNote
    | AddChordNote
    | InsertEvent
    | RestoreReadEvents
    | SetVoice
)
"""One change to a score. New fix kinds join this union."""


def voice_id_of_edit(edit: ScoreEdit) -> VoiceId | None:
    """The voice whose notes and rests the edit changes; None for signs of the bar."""
    match edit:
        case AppendRest() | InsertEvent() | RestoreReadEvents():
            return voice_id_of_bar(measure_id=edit.element_id, voice_number=edit.voice_number)
        case SetVoice():
            number = edit.voice.voice_number
            return voice_id_of_bar(measure_id=edit.element_id, voice_number=number)
        case (
            ReplaceEvent()
            | SetLyrics()
            | SetArticulations()
            | RemoveTie()
            | RemoveEvent()
            | RemoveChordNote()
            | AddChordNote()
        ):
            return voice_id_of_element(edit.element_id)
        case (
            SetPrintedKeySignature() | SetPrintedClef() | SetDynamic() | SetSpanner() | KeepAsRead()
        ):
            return None
        case _:
            assert_never(edit)

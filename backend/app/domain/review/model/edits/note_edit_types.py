"""Edits of notes and rests."""

from dataclasses import dataclass

from app.domain.score.basics.duration import Duration
from app.domain.score.basics.element_id import ElementId, require_valid_element_id
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import EventReading
from app.domain.score.model.measure import FIRST_VOICE_NUMBER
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

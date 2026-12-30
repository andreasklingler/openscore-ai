"""Edits of what a bar prints, of a whole voice of it, and of which bars there are."""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.basics.element_id import ElementId, require_valid_element_id
from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER, Clef, KeySignature
from app.domain.score.model.measure import FIRST_VOICE_NUMBER, Voice
from app.domain.shared.validation import require_at_least


class BarAction(StrEnum):
    """What happens to the bars at the user's note."""

    INSERT_BEFORE = "insert_before"
    INSERT_AFTER = "insert_after"
    REMOVE = "remove"


@dataclass(frozen=True, slots=True, kw_only=True)
class InsertBar:
    """Add a bar of rests to every part, before or after a bar.

    Attributes:
        element_id: The bar it stands next to.
        note_id: The note or rest at which the user added it.
        is_after: Whether it follows that bar.
        bar_number: The number in the new bar's id.
    """

    element_id: ElementId
    note_id: ElementId
    is_after: bool
    bar_number: int

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.note_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveBar:
    """Take a bar out of every part.

    Attributes:
        element_id: The bar.
        note_id: The note or rest at which the user removed it.
    """

    element_id: ElementId
    note_id: ElementId

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.note_id)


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


BarEdit = SetPrintedKeySignature | SetPrintedClef | InsertBar | RemoveBar
"""Edits of a bar as a whole: what it prints, or whether it is there."""

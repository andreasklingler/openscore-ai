"""Score edits: the single changes a suggested fix is made of.

Each edit names its target by element id, so an accepted edit can be stored and applied again
after a page is read again (ids are stable). New fix kinds join the `ScoreEdit` union, and
pyright then points at every `match` that has to handle them.
"""

from dataclasses import dataclass

from app.domain.score.element_id import ElementId, require_valid_element_id
from app.domain.score.provenance import EventReading
from app.domain.score.signatures import FIRST_STAFF_NUMBER, Clef, KeySignature
from app.domain.validation import require_at_least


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


type ScoreEdit = ReplaceEvent | RemoveTie | SetPrintedKeySignature | SetPrintedClef
"""One change to a score. New fix kinds join this union."""

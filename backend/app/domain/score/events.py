"""The events of a voice: in v1 notes and rests.

Every function that handles events uses an exhaustive `match` ending in `typing.assert_never`,
so pyright points at each place to update when a new event type joins the `Event` union.
"""

from dataclasses import dataclass

from app.domain.score.duration import Duration
from app.domain.score.element_id import ElementId, require_valid_element_id
from app.domain.score.pitch import Pitch
from app.domain.score.provenance import Provenance


@dataclass(frozen=True, slots=True, kw_only=True)
class Note:
    """A single note.

    Attributes:
        element_id: Stable id, unique within the score.
        pitch: The sounding pitch.
        duration: The written duration.
        tied_to_next: Whether a tie leads to the next event of the same voice line, also across
            bar lines and page breaks.
        provenance: Where the note was read and how sure the AI was.
    """

    element_id: ElementId
    pitch: Pitch
    duration: Duration
    tied_to_next: bool = False
    provenance: Provenance

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class Rest:
    """A rest.

    Attributes:
        element_id: Stable id, unique within the score.
        duration: The written duration.
        is_full_measure: Whether the rest fills the whole measure. Its length is then the
            measure's length, not its written duration (a whole rest in a 3/4 bar lasts 3/4).
        provenance: Where the rest was read and how sure the AI was.
    """

    element_id: ElementId
    duration: Duration
    is_full_measure: bool = False
    provenance: Provenance

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


type Event = Note | Rest
"""One event in a voice. New event types (chords, grace notes, tuplets) join this union."""

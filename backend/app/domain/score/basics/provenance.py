"""Where an element came from: its place on the page image and how sure the AI was.

Review uses this to highlight an element on the page image and to offer other readings.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.basics.duration import (
    Duration,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_fraction_of_one,
)

FIRST_PAGE_NUMBER = 1
FIRST_SYSTEM_NUMBER = 1
MAIN_SOURCE_NUMBER = 1
"""The source number of the job's own sheet, the full score."""
FIRST_PART_SHEET_SOURCE_NUMBER = MAIN_SOURCE_NUMBER + 1


class ProvenanceOrigin(StrEnum):
    """How an element came into the score.

    Attributes:
        READ: Read from the page image.
        PADDED: Added to keep the measure columns aligned; nothing was read for it. Page
            conversion adds it where a staff has fewer measures than the others of its system,
            assembly where a system has no staff for a part.
        IMPLIED_BY_LAYOUT: A rest for a part that a system leaves out; nothing was read for it.
    """

    READ = "read"
    PADDED = "padded"
    IMPLIED_BY_LAYOUT = "implied_by_layout"


@dataclass(frozen=True, slots=True, kw_only=True)
class BoundingBox:
    """A rectangle on the page image, relative to the page size.

    (0, 0) is the top left corner and (1, 1) the bottom right corner of the page.

    Attributes:
        x0: Left edge, 0 to 1.
        y0: Top edge, 0 to 1.
        x1: Right edge, 0 to 1, right of x0.
        y1: Bottom edge, 0 to 1, below y0.
    """

    x0: float
    y0: float
    x1: float
    y1: float

    def __post_init__(self) -> None:
        """Check that the box lies on the page and has a positive width and height."""
        require_fraction_of_one(field_name="x0", value=self.x0)
        require_fraction_of_one(field_name="y0", value=self.y0)
        require_fraction_of_one(field_name="x1", value=self.x1)
        require_fraction_of_one(field_name="y1", value=self.y1)
        if self.x0 >= self.x1:
            message = f"x0 must be left of x1, got x0={self.x0}, x1={self.x1}"
            raise InvalidDomainValueError(message)
        if self.y0 >= self.y1:
            message = f"y0 must be above y1, got y0={self.y0}, y1={self.y1}"
            raise InvalidDomainValueError(message)


def bounding_box_around(boxes: Sequence[BoundingBox]) -> BoundingBox:
    """Return the smallest box that holds all the given boxes.

    Args:
        boxes: Boxes on the same page, at least one.
    """
    return BoundingBox(
        x0=min(box.x0 for box in boxes),
        y0=min(box.y0 for box in boxes),
        x1=max(box.x1 for box in boxes),
        y1=max(box.y1 for box in boxes),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteReading:
    """Another way to read an event: as this note.

    Attributes:
        pitch: The written pitch of this reading.
        duration: The written duration of this reading.
        tied_to_next: Whether this reading has a tie to the next event of its voice line.
    """

    pitch: Pitch
    duration: Duration
    tied_to_next: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class RestReading:
    """Another way to read an event: as this rest.

    Attributes:
        duration: The written duration of this reading.
        is_full_measure: Whether this reading is a rest that fills the whole measure.
    """

    duration: Duration
    is_full_measure: bool = False


type EventReading = NoteReading | RestReading
"""The content of a note or rest, without id and provenance."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AlternativeReading:
    """A reading the AI considered besides its best guess.

    Attributes:
        reading: The alternative note or rest.
        confidence: How likely the AI thinks this reading is, 0 to 1.
    """

    reading: EventReading
    confidence: float

    def __post_init__(self) -> None:
        """Check that the confidence is between 0 and 1."""
        require_fraction_of_one(field_name="confidence", value=self.confidence)


@dataclass(frozen=True, slots=True, kw_only=True)
class Provenance:
    """Where an element was read and how sure the AI was about it.

    Attributes:
        page_number: The page the element was read from, counted from 1.
        bounding_box: Where the element is on that page.
        confidence: How sure the AI is about its best guess, 0 to 1.
        alternative_readings: Other readings of the same note or rest, empty when the AI is
            sure. Measures have none, because the AI reads alternatives only for events.
        system_number: The system on the page the element is in, counted from 1 from the top;
            `None` in scores stored before pages were read system by system.
        origin: Whether the element was read or added as padding.
        source_number: Which of the job's PDFs `page_number` belongs to: the full score (1) or a
            part sheet (2 and up).
    """

    page_number: int
    bounding_box: BoundingBox
    confidence: float
    alternative_readings: tuple[AlternativeReading, ...] = ()
    system_number: int | None = None
    origin: ProvenanceOrigin = ProvenanceOrigin.READ
    source_number: int = MAIN_SOURCE_NUMBER

    def __post_init__(self) -> None:
        """Check the page, system and source numbers and the confidence."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        if self.system_number is not None:
            require_at_least(
                field_name="system_number", value=self.system_number, minimum=FIRST_SYSTEM_NUMBER
            )
        require_at_least(
            field_name="source_number", value=self.source_number, minimum=MAIN_SOURCE_NUMBER
        )
        require_fraction_of_one(field_name="confidence", value=self.confidence)

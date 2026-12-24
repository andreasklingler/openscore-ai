"""One place where the score and a part sheet do not say the same."""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    EventReading,
    Provenance,
)


class DisagreementKind(StrEnum):
    """What differs between score and part sheet."""

    DIFFERENT_EVENT = "different_event"
    """Both have a note or rest here, but not the same one."""
    EVENT_MISSING_IN_SCORE = "event_missing_in_score"
    """The sheet has a note or rest the score does not have."""
    EVENT_MISSING_IN_SHEET = "event_missing_in_sheet"
    """The score has a note or rest the sheet does not have."""
    MEASURE_MISSING_IN_SCORE = "measure_missing_in_score"
    """The sheet has bars the score does not have."""
    MEASURE_MISSING_AT_START = "measure_missing_at_start"
    """The sheet has bars before the score's first one."""
    MEASURE_MISSING_IN_SHEET = "measure_missing_in_sheet"
    """The score has a bar with notes the sheet does not have."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceDisagreement:
    """A difference between the score and a part sheet, pointing at a score element.

    The sheet's content is copied, not referred to, so an accepted fix still applies after the
    sheet is read again or removed.

    Attributes:
        kind: What differs.
        measure_id: The score measure the difference is in, or is closest to.
        voice_number: The voice of that measure that was compared.
        score_element_id: The score note or rest concerned, or the measure when there is none.
        previous_element_id: For a missing event, the score note or rest it would follow.
        sheet_source_number: Which part sheet disagrees.
        sheet_element_id: The sheet's note, rest or measure, None when the sheet has none.
        sheet_provenance: Where the sheet has the passage: that note, or else the bar.
        score_reading: What the score says, None when it has nothing or a chord here.
        sheet_reading: What the sheet says, None when it has nothing or a chord here.
    """

    kind: DisagreementKind
    measure_id: ElementId
    voice_number: int
    score_element_id: ElementId
    previous_element_id: ElementId | None = None
    sheet_source_number: int
    sheet_element_id: ElementId | None = None
    sheet_provenance: Provenance | None = None
    score_reading: EventReading | None = None
    sheet_reading: EventReading | None = None

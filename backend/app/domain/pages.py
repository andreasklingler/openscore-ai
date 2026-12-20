"""One page after transcription: the level between the AI output and the assembled `Score`.

The transcription stage turns each page into a `TranscribedPage` or a `FailedPage`; assembly
joins the transcribed pages into one `Score`.
"""

from dataclasses import dataclass

from app.domain.jobs import PageFailureReason
from app.domain.score.element_id import ElementId
from app.domain.score.measure import MeasureContentsToCheck, Voice, check_measure_contents
from app.domain.score.provenance import FIRST_PAGE_NUMBER, Provenance
from app.domain.score.signatures import KeySignature, StaffClef, TimeSignature
from app.domain.validation import require_at_least


@dataclass(frozen=True, slots=True, kw_only=True)
class PageMeasure:
    """A measure as read from one page, before assembly gives it its running index.

    Holds the same fields as `Measure` except `index`. A field added to `Measure` must be added
    here too and copied in `assemble_score_from_pages`.

    Attributes:
        element_id: Stable id built from part and page, e.g. `P1-pg3-m2`.
        printed_number: The measure number printed on the sheet, if any.
        printed_time_signature: The time signature printed in this measure, if any.
        printed_key_signature: The key signature printed in this measure, if any.
        printed_clefs: The clefs printed in this measure, at most one per staff.
        voices: The voices of this measure, at least one.
        provenance: Where the measure was read and how sure the AI was.
    """

    element_id: ElementId
    printed_number: str | None = None
    printed_time_signature: TimeSignature | None = None
    printed_key_signature: KeySignature | None = None
    printed_clefs: tuple[StaffClef, ...] = ()
    voices: tuple[Voice, ...]
    provenance: Provenance

    def __post_init__(self) -> None:
        """Check the element id, the voices and the printed clefs."""
        contents = MeasureContentsToCheck(
            element_id=self.element_id, voices=self.voices, printed_clefs=self.printed_clefs
        )
        check_measure_contents(contents)


@dataclass(frozen=True, slots=True, kw_only=True)
class TranscribedPage:
    """A page that was read.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        measures: The measures in reading order: top system first, left to right.
    """

    page_number: int
    measures: tuple[PageMeasure, ...]

    def __post_init__(self) -> None:
        """Check that the page number is counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class FailedPage:
    """A page that could not be read. Review shows it as a page issue with a retry action.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        reason: Why the page could not be read.
    """

    page_number: int
    reason: PageFailureReason

    def __post_init__(self) -> None:
        """Check that the page number is counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )

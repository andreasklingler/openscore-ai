"""One page after transcription: the level between the AI output and the assembled `Score`.

Reading turns each page into a `MultiStaffPage` or a `FailedPage`. Assembly takes each part's
measures out of the read pages, one `TranscribedPage` per part and page, and joins them into one
`Score`.
"""

from dataclasses import dataclass, field

from app.domain.jobs.job import (
    PageFailureReason,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
    FIRST_SYSTEM_NUMBER,
    Provenance,
)
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.marks.directions import (
    Direction,
)
from app.domain.score.marks.jumps import (
    NO_JUMP_MARKS,
    JumpMarks,
)
from app.domain.score.marks.repeats import (
    NO_REPEAT_MARKS,
    RepeatMarks,
)
from app.domain.score.marks.spanners import (
    SpannerEndKind,
)
from app.domain.score.model.measure import (
    MeasureContentsToCheck,
    Voice,
    check_measure_contents,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_counted_from_one,
    require_not_empty,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SpannerEnd:
    """An end of a slur or hairpin, at an event of a voice of its measure.

    It names the event by its place, not its id, so it stays right when assembly gives the
    voice another number and the event another id.

    Attributes:
        voice_number: The voice of the measure.
        event_index: The event in that voice, counted from 0.
        kind: Which end it is.
    """

    voice_number: int
    event_index: int
    kind: SpannerEndKind


@dataclass(frozen=True, slots=True, kw_only=True)
class PageMeasure:
    """A measure as read from one page, before assembly gives it its running index.

    Holds the same fields as `Measure` except `index`. A field added to `Measure` must be added
    here too and copied in `assemble_part_from_pages`.

    Attributes:
        element_id: Stable id built from part and page, e.g. `P1-pg3-m2`.
        printed_number: The measure number printed on the sheet, if any.
        printed_time_signature: The time signature printed in this measure, if any.
        printed_key_signature: The key signature printed in this measure, if any.
        printed_clefs: The clefs printed in this measure, at most one per staff.
        voices: The voices of this measure, at least one.
        directions: Dynamics, words, rehearsal marks and clef changes placed in this measure.
        spanner_ends: The ends of slurs and hairpins at its events; assembly pairs them.
        repeat_marks: The repeat signs and ending bracket of the measure.
        closing_bar_line: The double or final bar line at its right, or None for a single one.
        jump_marks: Its D.C., D.S., Fine, segno and coda signs.
        provenance: Where the measure was read and how sure the AI was.
    """

    element_id: ElementId
    printed_number: str | None = None
    printed_time_signature: TimeSignature | None = None
    printed_key_signature: KeySignature | None = None
    printed_clefs: tuple[StaffClef, ...] = ()
    voices: tuple[Voice, ...]
    directions: tuple[Direction, ...] = ()
    spanner_ends: tuple[SpannerEnd, ...] = ()
    repeat_marks: RepeatMarks = NO_REPEAT_MARKS
    closing_bar_line: ClosingBarLine | None = None
    jump_marks: JumpMarks = NO_JUMP_MARKS
    provenance: Provenance

    def __post_init__(self) -> None:
        """Check the element id, the voices and the printed clefs."""
        contents = MeasureContentsToCheck(
            element_id=self.element_id, voices=self.voices, printed_clefs=self.printed_clefs
        )
        check_measure_contents(contents)


@dataclass(frozen=True, slots=True, kw_only=True)
class TranscribedPage:
    """The measures one part has on a page that was read.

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


@dataclass(frozen=True, slots=True, kw_only=True)
class PageMetadata:
    """Title, composer and date as printed on a page; each `None` where not printed.

    Attributes:
        title: The piece's title.
        composer: The composer, as printed.
        date_text: A date or year, as printed, e.g. `1723` or `um 1800`.
    """

    title: str | None = None
    composer: str | None = None
    date_text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PageStaff:
    """One staff of one system on a page, with its measures left to right.

    Attributes:
        staff_number: The staff's place in its system, counted from 1 from the top.
        part_label: The part name printed at the staff's start, e.g. `Sopran` or `S.`, if any.
        measures: The measures left to right, padded so every staff of the system has as
            many measures as the others.
    """

    staff_number: int
    part_label: str | None = None
    measures: tuple[PageMeasure, ...]

    def __post_init__(self) -> None:
        """Check that the staff number is counted from 1."""
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PageSystem:
    """One system on a page: staves read at the same time, with their measures in columns.

    The n-th measure of every staff is the same measure column, so its staves hold the same
    number of measures.

    Attributes:
        system_number: The system's place on the page, counted from 1 from the top.
        staves: The staves from top to bottom, numbered 1, 2, ... in that order.
    """

    system_number: int
    staves: tuple[PageStaff, ...]

    def __post_init__(self) -> None:
        """Check the system number, the staff numbering and the measure columns."""
        require_at_least(
            field_name="system_number", value=self.system_number, minimum=FIRST_SYSTEM_NUMBER
        )
        require_not_empty(field_name="staves", values=self.staves)
        staff_numbers = [staff.staff_number for staff in self.staves]
        require_counted_from_one(field_name="staff numbers", numbers=staff_numbers)
        measure_counts = {len(staff.measures) for staff in self.staves}
        if len(measure_counts) > 1:
            message = f"staves of a system must have the same measure count, got {measure_counts}"
            raise InvalidDomainValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class MultiStaffPage:
    """A page read as systems of several staves, before staves are assigned to parts.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        metadata: Title, composer and date printed on this page.
        systems: The systems from top to bottom, numbered 1, 2, ... in that order. Staff counts
            may differ between systems; part assignment reports that as a page issue.
    """

    page_number: int
    metadata: PageMetadata = field(default_factory=PageMetadata)
    systems: tuple[PageSystem, ...]

    def __post_init__(self) -> None:
        """Check the page number and the system numbering."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        system_numbers = [system.system_number for system in self.systems]
        require_counted_from_one(field_name="system numbers", numbers=system_numbers)

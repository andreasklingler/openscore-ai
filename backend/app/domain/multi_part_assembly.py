"""Multi-part assembly: join pages of several staves into one `Score` with several parts.

Part assignment decides which staff belongs to which part. Assembly takes each part's measures
out of the pages and joins them page by page, so every part gets the same measure indexes. See
conversion and assembly in docs/spec/modules/transcription.md. Pure domain code without I/O.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.assembly import (
    NoMeasuresToAssembleError,
    PartIdentity,
    assemble_part_from_pages,
)
from app.domain.measure_columns import FIRST_COLUMN_NUMBER, MeasureColumn, padded_page_measure
from app.domain.pages import (
    FailedPage,
    MultiStaffPage,
    PageMeasure,
    PageStaff,
    PageSystem,
    TranscribedPage,
)
from app.domain.part_assignment import (
    PartAssignment,
    StaffPosition,
    staff_assignments_from_pages,
    staff_positions_on_page,
)
from app.domain.score.element_id import ElementId
from app.domain.score.provenance import bounding_box_around
from app.domain.score.score import Part, Score
from app.domain.validation import InvalidDomainValueError


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreMetadata:
    """Title, composer and date of the whole piece; each `None` where no page prints it.

    Attributes:
        title: The piece's title.
        composer: The composer, as printed.
        date_text: A date or year, as printed.
    """

    title: str | None = None
    composer: str | None = None
    date_text: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _AssignedPart:
    """A part together with the staves it is written on.

    Attributes:
        identity: The part's id and name.
        staff_positions: Every staff of the sheet that is assigned to the part.
    """

    identity: PartIdentity
    staff_positions: frozenset[StaffPosition]


def assemble_score_with_parts_by_position(pages: Sequence[MultiStaffPage | FailedPage]) -> Score:
    """Assign the staves of all read pages to parts by position, then join the pages.

    The first reading of a sheet and every page retry use this function on all pages of the
    sheet. A staff read before keeps its part, because its place in its system decides. A
    retried page can still rename parts, if it now holds the sheet's first system, and add
    parts, if one of its systems has more staves than all others.

    Args:
        pages: Every page of the sheet, read or failed, in any order.

    Raises:
        InvalidDomainValueError: If two pages have the same page number.
        NoMeasuresToAssembleError: If the read pages hold no measure at all.
    """
    read_pages = [page for page in pages if isinstance(page, MultiStaffPage)]
    part_assignment = staff_assignments_from_pages(read_pages)
    return assemble_score_from_multi_staff_pages(pages=pages, part_assignment=part_assignment)


def assemble_score_from_multi_staff_pages(
    *,
    pages: Sequence[MultiStaffPage | FailedPage],
    part_assignment: PartAssignment,
) -> Score:
    """Join the read pages of one sheet into a `Score` with one part per assigned part.

    Every part gets one measure per measure column of the read pages, so the same index means
    the same moment in all parts. Where a system has no staff for a part, the part is filled
    with padded measures. Page order, failed pages and ties into them are handled per part as
    in `assemble_part_from_pages`.

    Read measures keep the ids of page conversion, which names staff k `Pk`. So a system that
    leaves out a part must be assigned by position, as part assignment does; otherwise a
    padded measure can get the id of a read one, which `Score` rejects.

    Args:
        pages: Every page of the sheet, read or failed, in any order.
        part_assignment: The parts of the sheet and the part of every staff on the read pages.

    Returns:
        The score, with the title, composer and date printed on the pages.

    Raises:
        InvalidDomainValueError: If two pages have the same page number, a staff is assigned
            to no part, two staves of one system are assigned to the same part, or an element
            id occurs twice.
        NoMeasuresToAssembleError: If the read pages hold no measure at all.
    """
    read_pages = [page for page in pages if isinstance(page, MultiStaffPage)]
    _require_every_staff_is_assigned(read_pages=read_pages, part_assignment=part_assignment)
    if len(part_assignment.parts) == 0:
        message = "the sheet has no part"
        raise NoMeasuresToAssembleError(message)
    parts = tuple(
        _assemble_assigned_part(pages=pages, assigned_part=assigned_part)
        for assigned_part in _assigned_parts(part_assignment)
    )
    metadata = score_metadata_from_page_output(read_pages)
    return Score(
        title=metadata.title,
        composer=metadata.composer,
        date_text=metadata.date_text,
        parts=parts,
    )


def score_metadata_from_page_output(pages: Sequence[MultiStaffPage]) -> ScoreMetadata:
    """Take the title, composer and date, each from the lowest page that prints it.

    The three can come from different pages, for example a title page and the first page of
    music.

    Args:
        pages: The pages that were read, in any order.
    """
    pages_in_order = sorted(pages, key=_page_number_of)
    page_metadata = [page.metadata for page in pages_in_order]
    return ScoreMetadata(
        title=_first_printed_text([metadata.title for metadata in page_metadata]),
        composer=_first_printed_text([metadata.composer for metadata in page_metadata]),
        date_text=_first_printed_text([metadata.date_text for metadata in page_metadata]),
    )


def _page_number_of(page: MultiStaffPage) -> int:
    return page.page_number


def _first_printed_text(texts: Sequence[str | None]) -> str | None:
    """Return the first text that is neither missing nor empty."""
    for text in texts:
        if text:
            return text
    return None


def _require_every_staff_is_assigned(
    *, read_pages: Sequence[MultiStaffPage], part_assignment: PartAssignment
) -> None:
    """Check that no staff would be left out of the score unnoticed."""
    assigned_positions = {assignment.position for assignment in part_assignment.staff_assignments}
    for page in read_pages:
        for position in staff_positions_on_page(page):
            if position not in assigned_positions:
                message = f"no part is assigned to {position}"
                raise InvalidDomainValueError(message)


def _assigned_parts(part_assignment: PartAssignment) -> list[_AssignedPart]:
    """Collect the staves of every part, in part order."""
    assigned_parts: list[_AssignedPart] = []
    for part_identity in part_assignment.parts:
        staff_positions = frozenset(
            assignment.position
            for assignment in part_assignment.staff_assignments
            for voice in assignment.voices
            if voice.part_id == part_identity.element_id
        )
        assigned_parts.append(
            _AssignedPart(identity=part_identity, staff_positions=staff_positions)
        )
    return assigned_parts


def _assemble_assigned_part(
    *, pages: Sequence[MultiStaffPage | FailedPage], assigned_part: _AssignedPart
) -> Part:
    pages_of_part: list[TranscribedPage | FailedPage] = []
    for page in pages:
        if isinstance(page, FailedPage):
            pages_of_part.append(page)
        else:
            pages_of_part.append(_page_of_part(page=page, assigned_part=assigned_part))
    return assemble_part_from_pages(pages=pages_of_part, part_identity=assigned_part.identity)


def _page_of_part(*, page: MultiStaffPage, assigned_part: _AssignedPart) -> TranscribedPage:
    """Take one part's measures out of a page: one per measure column of the page."""
    measures: list[PageMeasure] = []
    for system in page.systems:
        staff = _staff_of_part_in_system(
            system=system, page_number=page.page_number, assigned_part=assigned_part
        )
        if staff is None:
            first_column = MeasureColumn(
                page_number=page.page_number,
                system_number=system.system_number,
                column_number=FIRST_COLUMN_NUMBER + len(measures),
            )
            padded_measures = _padded_measures_for_system(
                system=system, first_column=first_column, part_id=assigned_part.identity.element_id
            )
            measures.extend(padded_measures)
        else:
            measures.extend(staff.measures)
    return TranscribedPage(page_number=page.page_number, measures=tuple(measures))


def _staff_of_part_in_system(
    *, system: PageSystem, page_number: int, assigned_part: _AssignedPart
) -> PageStaff | None:
    """Return the staff a part is written on in a system, `None` where it has none."""
    staves_of_part: list[PageStaff] = []
    for staff in system.staves:
        position = StaffPosition(
            page_number=page_number,
            system_number=system.system_number,
            staff_number=staff.staff_number,
        )
        if position in assigned_part.staff_positions:
            staves_of_part.append(staff)
    if len(staves_of_part) > 1:
        message = (
            f"part {assigned_part.identity.element_id} has {len(staves_of_part)} staves in "
            f"system {system.system_number} on page {page_number}, expected at most one"
        )
        raise InvalidDomainValueError(message)
    return staves_of_part[0] if staves_of_part else None


def _padded_measures_for_system(
    *, system: PageSystem, first_column: MeasureColumn, part_id: ElementId
) -> list[PageMeasure]:
    """Build one empty measure per column of a system that has no staff for a part.

    Each box holds the whole column, because the part has no place of its own in the system.
    """
    measures_by_column = zip(*(staff.measures for staff in system.staves), strict=True)
    padded_measures: list[PageMeasure] = []
    for column_offset, measures_in_column in enumerate(measures_by_column):
        measure_column = MeasureColumn(
            page_number=first_column.page_number,
            system_number=first_column.system_number,
            column_number=first_column.column_number + column_offset,
        )
        column_box = bounding_box_around(
            [measure.provenance.bounding_box for measure in measures_in_column]
        )
        padded_measure = padded_page_measure(
            part_id=part_id, measure_column=measure_column, bounding_box=column_box
        )
        padded_measures.append(padded_measure)
    return padded_measures

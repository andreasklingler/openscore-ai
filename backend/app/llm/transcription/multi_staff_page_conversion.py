"""Turn the validated AI output for one page of several staves into a `MultiStaffPage`.

Built beside the v1 conversion (`page_conversion.py`), whose measure, note and rest conversion
it reuses, and not live until the pipeline switches to parts. Pure, without I/O. See conversion
and assembly in docs/spec/modules/transcription.md.

Measures on a page are numbered by measure *column*: the n-th measure of every staff of a
system has the same number, and the next system goes on from there. A staff with fewer
measures than the others of its system is padded at its end with empty measures, so ids line
up across parts: `P2-pg3-m5-v1-e4` is part 2, page 3, measure column 5, voice 1, fourth event.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.pages import MultiStaffPage, PageMeasure, PageMetadata, PageStaff, PageSystem
from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.score.measure import FIRST_VOICE_NUMBER, Voice
from app.domain.score.provenance import (
    FIRST_PAGE_NUMBER,
    FIRST_SYSTEM_NUMBER,
    BoundingBox,
    Provenance,
    ProvenanceOrigin,
)
from app.domain.score.signatures import FIRST_STAFF_NUMBER
from app.domain.validation import InvalidDomainValueError
from app.llm.transcription.multi_staff_output_schema import (
    MultiStaffPageOutput,
    StaffOutput,
    staff_outputs_by_system,
)
from app.llm.transcription.output_schema import MeasureOutput
from app.llm.transcription.page_conversion import (
    FIRST_NUMBER_ON_PAGE,
    MeasureOnPage,
    UnconvertibleAiOutputError,
    bounding_box_from_output,
    measures_standing_for,
    page_measure_from_output,
)

PADDED_MEASURE_CONFIDENCE = 0.0
"""Nothing was read for a padded measure, so nothing about it is sure."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _ReadStaff:
    """A staff as the AI read it, with multi-measure rests already expanded.

    Attributes:
        staff_number: The staff in its system, counted from 1 from the top.
        part_label: The part name printed at the staff's start, as the AI read it.
        measure_outputs: The read measures left to right; none is a multi-measure rest.
    """

    staff_number: int
    part_label: str | None
    measure_outputs: tuple[MeasureOutput, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _SystemOnPage:
    """A system's place on the page and the measure columns its staves fill.

    Attributes:
        page_number: The page the system is on, counted from 1.
        system_number: The system on the page, counted from 1 from the top.
        first_column_number: The number of the system's first measure column on the page.
        column_boxes: Per column of the system, left to right: the box around the measures
            read in that column. As many as the most measures any staff of the system holds.
    """

    page_number: int
    system_number: int
    first_column_number: int
    column_boxes: tuple[BoundingBox, ...]


def require_multi_staff_output_converts(output: MultiStaffPageOutput) -> None:
    """Check that the output converts into a `MultiStaffPage`, without keeping the page.

    The same safeguard as `require_ai_output_converts` for v1: an answer the score model
    rejects must count as invalid output (retried, never stored).

    Raises:
        UnconvertibleAiOutputError: If the score model rejects the output. The message names
            only the error type, never the values, which are sheet contents.
    """
    try:
        multi_staff_page_from_ai_output(output=output, page_number=FIRST_PAGE_NUMBER)
    except InvalidDomainValueError as error:
        message = f"the score model rejects the output ({type(error).__name__})"
        raise UnconvertibleAiOutputError(message) from None


def multi_staff_page_from_ai_output(
    *, output: MultiStaffPageOutput, page_number: int
) -> MultiStaffPage:
    """Convert the AI output for one page into a `MultiStaffPage`.

    Staff k of every system gets the part id `Pk` (v2: part k is the k-th staff of every
    system). Every staff reads one voice, voice 1 on staff 1 of its part. A multi-measure rest
    becomes one measure per measure it stands for, before the columns are counted.

    Args:
        output: The validated AI output for the page.
        page_number: The page in the uploaded PDF, counted from 1.

    Returns:
        The page with its systems from top to bottom.
    """
    systems: list[PageSystem] = []
    first_column_number = FIRST_NUMBER_ON_PAGE
    # The schema checked that systems are numbered 1, 2, ... without gaps, so the n-th group
    # is system n.
    staff_outputs_of_systems = staff_outputs_by_system(staves=output.staves)
    for system_number, staff_outputs in enumerate(
        staff_outputs_of_systems, start=FIRST_SYSTEM_NUMBER
    ):
        read_staves = tuple(
            _read_staff_from_output(staff_output=staff_output) for staff_output in staff_outputs
        )
        system_on_page = _SystemOnPage(
            page_number=page_number,
            system_number=system_number,
            first_column_number=first_column_number,
            column_boxes=_column_boxes(read_staves=read_staves),
        )
        system = _page_system(read_staves=read_staves, system_on_page=system_on_page)
        systems.append(system)
        first_column_number += len(system_on_page.column_boxes)
    return MultiStaffPage(
        page_number=page_number,
        metadata=_page_metadata_from_output(output=output),
        systems=tuple(systems),
    )


def _read_staff_from_output(*, staff_output: StaffOutput) -> _ReadStaff:
    """Take a staff's number, label and measures, with every multi-measure rest expanded."""
    measure_outputs: list[MeasureOutput] = []
    for measure_output in staff_output.measures:
        measure_outputs.extend(measures_standing_for(measure_output=measure_output))
    return _ReadStaff(
        staff_number=staff_output.staff_number,
        part_label=_printed_text_or_none(staff_output.part_label),
        measure_outputs=tuple(measure_outputs),
    )


def _column_boxes(*, read_staves: Sequence[_ReadStaff]) -> tuple[BoundingBox, ...]:
    """Box each measure column of a system around the measures read in it, left to right."""
    column_count = max(len(read_staff.measure_outputs) for read_staff in read_staves)
    column_boxes: list[BoundingBox] = []
    for column_offset in range(column_count):
        boxes_in_column = [
            bounding_box_from_output(box=read_staff.measure_outputs[column_offset].box)
            for read_staff in read_staves
            if column_offset < len(read_staff.measure_outputs)
        ]
        column_boxes.append(_box_around(boxes=boxes_in_column))
    return tuple(column_boxes)


def _page_system(*, read_staves: Sequence[_ReadStaff], system_on_page: _SystemOnPage) -> PageSystem:
    """Convert the staves of one system, padding each to the system's column count."""
    staves: list[PageStaff] = []
    for read_staff in read_staves:
        read_measures = _read_page_measures(read_staff=read_staff, system_on_page=system_on_page)
        padded_measures = _padded_page_measures(
            read_staff=read_staff, system_on_page=system_on_page
        )
        staff = PageStaff(
            staff_number=read_staff.staff_number,
            part_label=read_staff.part_label,
            measures=(*read_measures, *padded_measures),
        )
        staves.append(staff)
    return PageSystem(system_number=system_on_page.system_number, staves=tuple(staves))


def _read_page_measures(
    *, read_staff: _ReadStaff, system_on_page: _SystemOnPage
) -> tuple[PageMeasure, ...]:
    """Convert the measures read on a staff, numbering them from the system's first column."""
    part_id = _part_id_for_staff(staff_number=read_staff.staff_number)
    measures: list[PageMeasure] = []
    for column_offset, measure_output in enumerate(read_staff.measure_outputs):
        measure_on_page = MeasureOnPage(
            element_id=_measure_id_in_column(
                part_id=part_id, system_on_page=system_on_page, column_offset=column_offset
            ),
            page_number=system_on_page.page_number,
            system_number=system_on_page.system_number,
        )
        measure = page_measure_from_output(
            measure_output=measure_output, measure_on_page=measure_on_page
        )
        measures.append(measure)
    return tuple(measures)


def _padded_page_measures(
    *, read_staff: _ReadStaff, system_on_page: _SystemOnPage
) -> tuple[PageMeasure, ...]:
    """Build empty measures for the columns after a staff's last read measure.

    Each holds voice 1 without events, and its provenance says it was padded, so a check can
    flag it. Its box spans the column's width and the staff's height, taken from the staff's
    read measures; a staff with none gets the whole column box.
    """
    part_id = _part_id_for_staff(staff_number=read_staff.staff_number)
    read_boxes = [
        bounding_box_from_output(box=measure_output.box)
        for measure_output in read_staff.measure_outputs
    ]
    staff_box = _box_around(boxes=read_boxes) if read_boxes else None
    first_padded_offset = len(read_staff.measure_outputs)
    padded_measures: list[PageMeasure] = []
    for column_offset in range(first_padded_offset, len(system_on_page.column_boxes)):
        column_box = system_on_page.column_boxes[column_offset]
        padded_box = column_box
        if staff_box is not None:
            padded_box = BoundingBox(
                x0=column_box.x0, y0=staff_box.y0, x1=column_box.x1, y1=staff_box.y1
            )
        provenance = Provenance(
            page_number=system_on_page.page_number,
            bounding_box=padded_box,
            confidence=PADDED_MEASURE_CONFIDENCE,
            system_number=system_on_page.system_number,
            origin=ProvenanceOrigin.PADDED,
        )
        empty_voice = Voice(
            voice_number=FIRST_VOICE_NUMBER, staff_number=FIRST_STAFF_NUMBER, events=()
        )
        element_id = _measure_id_in_column(
            part_id=part_id, system_on_page=system_on_page, column_offset=column_offset
        )
        padded_measure = PageMeasure(
            element_id=element_id, voices=(empty_voice,), provenance=provenance
        )
        padded_measures.append(padded_measure)
    return tuple(padded_measures)


def _box_around(*, boxes: Sequence[BoundingBox]) -> BoundingBox:
    """Return the smallest box that holds all the given boxes (at least one)."""
    return BoundingBox(
        x0=min(box.x0 for box in boxes),
        y0=min(box.y0 for box in boxes),
        x1=max(box.x1 for box in boxes),
        y1=max(box.y1 for box in boxes),
    )


def _part_id_for_staff(*, staff_number: int) -> ElementId:
    """Return the part id of the k-th staff of a system: `Pk`."""
    return element_id_from_text(f"P{staff_number}")


def _measure_id_in_column(
    *, part_id: ElementId, system_on_page: _SystemOnPage, column_offset: int
) -> ElementId:
    """Build the id of a staff's measure in a column of its system, e.g. `P2-pg3-m5`.

    Args:
        part_id: The part the staff belongs to.
        system_on_page: The system, with its page and first column number.
        column_offset: The column within the system, 0 for its first column.
    """
    column_number = system_on_page.first_column_number + column_offset
    return element_id_from_text(f"{part_id}-pg{system_on_page.page_number}-m{column_number}")


def _page_metadata_from_output(*, output: MultiStaffPageOutput) -> PageMetadata:
    """Take the title, composer and date printed on the page."""
    return PageMetadata(
        title=_printed_text_or_none(output.title),
        composer=_printed_text_or_none(output.composer),
        date_text=_printed_text_or_none(output.date_text),
    )


def _printed_text_or_none(text: str | None) -> str | None:
    """Strip surrounding spaces; treat text with nothing else as not printed."""
    if text is None:
        return None
    stripped_text = text.strip()
    if stripped_text == "":
        return None
    return stripped_text

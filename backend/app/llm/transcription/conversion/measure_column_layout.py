"""Lay out the staves of one page in measure columns: the part every output schema shares.

Measures on a page are numbered by measure *column*: the n-th measure of every staff of a
system has the same number, and the next system goes on from there. A staff with fewer
measures than the others of its system is padded at its end with empty measures, so ids line
up across staves: `P2-pg3-m5-v1-e4` is staff 2, page 3, measure column 5, voice 1, fourth event.
Pure, without I/O.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.domain.assembly.measure_columns import (
    MeasureColumn,
    measure_id_in_column,
    padded_page_measure,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
)
from app.domain.score.basics.provenance import (
    FIRST_SYSTEM_NUMBER,
    BoundingBox,
    bounding_box_around,
)
from app.domain.sheet.pages import (
    PageMeasure,
    PageStaff,
    PageSystem,
)
from app.llm.calls.output_model import (
    printed_text_or_none,
)
from app.llm.transcription.conversion.page_conversion import (
    FIRST_NUMBER_ON_PAGE,
    MeasureOnPage,
    bounding_box_from_output,
    measures_standing_for,
)
from app.llm.transcription.schemas.output_schema import (
    PrintedMeasureOutput,
)
from app.llm.transcription.schemas.staff_output_schema import (
    StaffHeaderOutput,
)


class MeasureConverter[MeasureT: PrintedMeasureOutput](Protocol):
    """Convert one measure of an output schema, giving it and its events their ids."""

    def __call__(self, *, measure_output: MeasureT, measure_on_page: MeasureOnPage) -> PageMeasure:
        """Convert the measure."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadStaff[MeasureT: PrintedMeasureOutput]:
    """A staff as the AI read it, with multi-measure rests already expanded.

    Attributes:
        staff_number: The staff in its system, counted from 1 from the top.
        part_label: The part name printed at the staff's start, as the AI read it.
        id_prefix: What the staff's measure ids start with, e.g. `P2` for the second staff.
        measure_outputs: The read measures left to right; none is a multi-measure rest.
    """

    staff_number: int
    part_label: str | None
    id_prefix: ElementId
    measure_outputs: tuple[MeasureT, ...]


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


@dataclass(frozen=True, slots=True, kw_only=True)
class _SystemLayoutOnPage[MeasureT: PrintedMeasureOutput]:
    """A system's place on the page and how to convert its measures."""

    system_on_page: _SystemOnPage
    convert_measure: MeasureConverter[MeasureT]


def read_staff_from_output[MeasureT: PrintedMeasureOutput](
    *, staff_output: StaffHeaderOutput, measure_outputs: Sequence[MeasureT]
) -> ReadStaff[MeasureT]:
    """Take a staff's number, label and measures, with every multi-measure rest expanded.

    Its measure ids name part `Pk` for staff k; assembly replaces it with the assigned part.
    """
    expanded_measure_outputs: list[MeasureT] = []
    for measure_output in measure_outputs:
        expanded_measure_outputs.extend(measures_standing_for(measure_output=measure_output))
    return ReadStaff(
        staff_number=staff_output.staff_number,
        part_label=printed_text_or_none(staff_output.part_label),
        id_prefix=element_id_from_text(f"P{staff_output.staff_number}"),
        measure_outputs=tuple(expanded_measure_outputs),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadPage[MeasureT: PrintedMeasureOutput]:
    """The staves of a page as read, grouped by system.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        systems: The staves of each system, systems and staves from the top.
    """

    page_number: int
    systems: tuple[tuple[ReadStaff[MeasureT], ...], ...]


def page_systems_from_read_page[MeasureT: PrintedMeasureOutput](
    *, read_page: ReadPage[MeasureT], convert_measure: MeasureConverter[MeasureT]
) -> tuple[PageSystem, ...]:
    """Put the read staves into measure columns, converting each measure.

    Args:
        read_page: The page's staves. The schema checked that systems are numbered 1, 2, ...
            without gaps, so the n-th group is system n.
        convert_measure: The conversion of the schema the staves were read with.

    Returns:
        The systems from top to bottom.
    """
    systems: list[PageSystem] = []
    first_column_number = FIRST_NUMBER_ON_PAGE
    for system_number, read_staves in enumerate(read_page.systems, start=FIRST_SYSTEM_NUMBER):
        system_on_page = _SystemOnPage(
            page_number=read_page.page_number,
            system_number=system_number,
            first_column_number=first_column_number,
            column_boxes=_column_boxes(read_staves=read_staves),
        )
        layout = _SystemLayoutOnPage(system_on_page=system_on_page, convert_measure=convert_measure)
        systems.append(_page_system(read_staves=read_staves, layout=layout))
        first_column_number += len(system_on_page.column_boxes)
    return tuple(systems)


def _column_boxes[MeasureT: PrintedMeasureOutput](
    *, read_staves: Sequence[ReadStaff[MeasureT]]
) -> tuple[BoundingBox, ...]:
    """Box each measure column of a system around the measures read in it, left to right."""
    column_count = max(len(read_staff.measure_outputs) for read_staff in read_staves)
    column_boxes: list[BoundingBox] = []
    for column_offset in range(column_count):
        boxes_in_column = [
            bounding_box_from_output(box=read_staff.measure_outputs[column_offset].box)
            for read_staff in read_staves
            if column_offset < len(read_staff.measure_outputs)
        ]
        column_boxes.append(bounding_box_around(boxes_in_column))
    return tuple(column_boxes)


def _page_system[MeasureT: PrintedMeasureOutput](
    *, read_staves: Sequence[ReadStaff[MeasureT]], layout: _SystemLayoutOnPage[MeasureT]
) -> PageSystem:
    """Convert the staves of one system, padding each to the system's column count."""
    staves: list[PageStaff] = []
    for read_staff in read_staves:
        read_measures = _read_page_measures(read_staff=read_staff, layout=layout)
        padded_measures = _padded_page_measures(
            read_staff=read_staff, system_on_page=layout.system_on_page
        )
        staff = PageStaff(
            staff_number=read_staff.staff_number,
            part_label=read_staff.part_label,
            measures=(*read_measures, *padded_measures),
        )
        staves.append(staff)
    return PageSystem(system_number=layout.system_on_page.system_number, staves=tuple(staves))


def _read_page_measures[MeasureT: PrintedMeasureOutput](
    *, read_staff: ReadStaff[MeasureT], layout: _SystemLayoutOnPage[MeasureT]
) -> tuple[PageMeasure, ...]:
    """Convert the measures read on a staff, numbering them from the system's first column."""
    system_on_page = layout.system_on_page
    measures: list[PageMeasure] = []
    for column_offset, measure_output in enumerate(read_staff.measure_outputs):
        measure_column = _measure_column(system_on_page=system_on_page, column_offset=column_offset)
        measure_on_page = MeasureOnPage(
            element_id=measure_id_in_column(
                part_id=read_staff.id_prefix, measure_column=measure_column
            ),
            page_number=system_on_page.page_number,
            system_number=system_on_page.system_number,
        )
        measure = layout.convert_measure(
            measure_output=measure_output, measure_on_page=measure_on_page
        )
        measures.append(measure)
    return tuple(measures)


def _padded_page_measures[MeasureT: PrintedMeasureOutput](
    *, read_staff: ReadStaff[MeasureT], system_on_page: _SystemOnPage
) -> tuple[PageMeasure, ...]:
    """Build empty measures for the columns after a staff's last read measure.

    Each box spans the column's width and the staff's height, taken from the staff's
    read measures; a staff with none gets the whole column box.
    """
    read_boxes = [
        bounding_box_from_output(box=measure_output.box)
        for measure_output in read_staff.measure_outputs
    ]
    staff_box = bounding_box_around(read_boxes) if read_boxes else None
    first_padded_offset = len(read_staff.measure_outputs)
    padded_measures: list[PageMeasure] = []
    for column_offset in range(first_padded_offset, len(system_on_page.column_boxes)):
        column_box = system_on_page.column_boxes[column_offset]
        padded_box = column_box
        if staff_box is not None:
            padded_box = BoundingBox(
                x0=column_box.x0, y0=staff_box.y0, x1=column_box.x1, y1=staff_box.y1
            )
        padded_measure = padded_page_measure(
            part_id=read_staff.id_prefix,
            measure_column=_measure_column(
                system_on_page=system_on_page, column_offset=column_offset
            ),
            bounding_box=padded_box,
        )
        padded_measures.append(padded_measure)
    return tuple(padded_measures)


def _measure_column(*, system_on_page: _SystemOnPage, column_offset: int) -> MeasureColumn:
    """Locate a column of a system on the page.

    Args:
        system_on_page: The system, with its page and first column number.
        column_offset: The column within the system, 0 for its first column.
    """
    return MeasureColumn(
        page_number=system_on_page.page_number,
        system_number=system_on_page.system_number,
        column_number=system_on_page.first_column_number + column_offset,
    )

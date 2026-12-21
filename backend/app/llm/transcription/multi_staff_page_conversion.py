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
from itertools import groupby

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
from app.llm.transcription.multi_staff_output_schema import MultiStaffPageOutput, StaffOutput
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
class SystemOnPage:
    """A system's place on the page and the measure columns its staves fill.

    Attributes:
        page_number: The page the system is on, counted from 1.
        system_number: The system on the page, counted from 1 from the top.
        first_column_number: The number of the system's first measure column on the page.
        column_count: How many measure columns the system has: the most measures any of its
            staves holds.
    """

    page_number: int
    system_number: int
    first_column_number: int
    column_count: int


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
    staff_outputs_of_systems = staff_outputs_by_system(output=output)
    for system_number, staff_outputs in enumerate(
        staff_outputs_of_systems, start=FIRST_SYSTEM_NUMBER
    ):
        system_on_page = SystemOnPage(
            page_number=page_number,
            system_number=system_number,
            first_column_number=first_column_number,
            column_count=column_count_of_system(staff_outputs=staff_outputs),
        )
        system = page_system_from_output(staff_outputs=staff_outputs, system_on_page=system_on_page)
        systems.append(system)
        first_column_number += system_on_page.column_count
    return MultiStaffPage(
        page_number=page_number,
        metadata=page_metadata_from_output(output=output),
        systems=tuple(systems),
    )


def staff_outputs_by_system(*, output: MultiStaffPageOutput) -> tuple[tuple[StaffOutput, ...], ...]:
    """Group the staves by system, systems from the top and staves from the top in each.

    The schema has already checked that systems and staves are numbered 1, 2, ... without gaps,
    so the n-th group is system n.
    """
    sorted_staves = sorted(
        output.staves, key=lambda staff: (staff.system_number, staff.staff_number)
    )
    staves_grouped_by_system = groupby(sorted_staves, key=lambda staff: staff.system_number)
    return tuple(tuple(system_staves) for _, system_staves in staves_grouped_by_system)


def expanded_measure_outputs(*, staff_output: StaffOutput) -> tuple[MeasureOutput, ...]:
    """List the staff's measures with every multi-measure rest turned into its measures."""
    expanded_measures: list[MeasureOutput] = []
    for measure_output in staff_output.measures:
        expanded_measures.extend(measures_standing_for(measure_output=measure_output))
    return tuple(expanded_measures)


def column_count_of_system(*, staff_outputs: Sequence[StaffOutput]) -> int:
    """Count the measure columns of a system: the most measures any of its staves holds."""
    measure_counts = [
        len(expanded_measure_outputs(staff_output=staff_output)) for staff_output in staff_outputs
    ]
    return max(measure_counts)


def page_system_from_output(
    *, staff_outputs: Sequence[StaffOutput], system_on_page: SystemOnPage
) -> PageSystem:
    """Convert the staves of one system, padding each to the system's column count."""
    staves = tuple(
        page_staff_from_output(staff_output=staff_output, system_on_page=system_on_page)
        for staff_output in staff_outputs
    )
    return PageSystem(system_number=system_on_page.system_number, staves=staves)


def page_staff_from_output(*, staff_output: StaffOutput, system_on_page: SystemOnPage) -> PageStaff:
    """Convert one staff: its read measures, then padded measures up to the column count."""
    part_id = part_id_for_staff(staff_number=staff_output.staff_number)
    measures: list[PageMeasure] = []
    read_measure_outputs = expanded_measure_outputs(staff_output=staff_output)
    for column_offset, measure_output in enumerate(read_measure_outputs):
        measure_on_page = MeasureOnPage(
            element_id=measure_id_in_column(
                part_id=part_id, system_on_page=system_on_page, column_offset=column_offset
            ),
            page_number=system_on_page.page_number,
            system_number=system_on_page.system_number,
        )
        measure = page_measure_from_output(
            measure_output=measure_output, measure_on_page=measure_on_page
        )
        measures.append(measure)
    staff_box = bounding_box_from_output(box=staff_output.box)
    for column_offset in range(len(read_measure_outputs), system_on_page.column_count):
        measure_id = measure_id_in_column(
            part_id=part_id, system_on_page=system_on_page, column_offset=column_offset
        )
        padded_measure = padded_page_measure(
            element_id=measure_id, staff_box=staff_box, system_on_page=system_on_page
        )
        measures.append(padded_measure)
    return PageStaff(
        staff_number=staff_output.staff_number,
        part_label=printed_text_or_none(staff_output.part_label),
        measures=tuple(measures),
    )


def part_id_for_staff(*, staff_number: int) -> ElementId:
    """Return the part id of the k-th staff of a system: `Pk`."""
    return element_id_from_text(f"P{staff_number}")


def measure_id_in_column(
    *, part_id: ElementId, system_on_page: SystemOnPage, column_offset: int
) -> ElementId:
    """Build the id of a staff's measure in a column of its system, e.g. `P2-pg3-m5`.

    Args:
        part_id: The part the staff belongs to.
        system_on_page: The system, with its page and first column number.
        column_offset: The column within the system, 0 for its first column.
    """
    column_number = system_on_page.first_column_number + column_offset
    return element_id_from_text(f"{part_id}-pg{system_on_page.page_number}-m{column_number}")


def padded_page_measure(
    *, element_id: ElementId, staff_box: BoundingBox, system_on_page: SystemOnPage
) -> PageMeasure:
    """Build an empty measure that fills a column a staff has no measure for.

    It holds voice 1 without events, has the staff's box in this system, and its provenance
    says it was padded, so a check can flag it.
    """
    empty_voice = Voice(voice_number=FIRST_VOICE_NUMBER, staff_number=FIRST_STAFF_NUMBER, events=())
    provenance = Provenance(
        page_number=system_on_page.page_number,
        bounding_box=staff_box,
        confidence=PADDED_MEASURE_CONFIDENCE,
        system_number=system_on_page.system_number,
        origin=ProvenanceOrigin.PADDED,
    )
    return PageMeasure(element_id=element_id, voices=(empty_voice,), provenance=provenance)


def page_metadata_from_output(*, output: MultiStaffPageOutput) -> PageMetadata:
    """Take the title, composer and date printed on the page."""
    return PageMetadata(
        title=printed_text_or_none(output.title),
        composer=printed_text_or_none(output.composer),
        date_text=printed_text_or_none(output.date_text),
    )


def printed_text_or_none(text: str | None) -> str | None:
    """Strip surrounding spaces; treat text with nothing else as not printed."""
    if text is None:
        return None
    stripped_text = text.strip()
    if stripped_text == "":
        return None
    return stripped_text

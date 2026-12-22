"""Turn the AI outputs of a sheet's pages into pages of staves with their parts assigned.

A page's ids name the parts, and which part a staff belongs to depends on the whole sheet, so
pages are converted only after all of them are read. See "Assembly with several parts" in
docs/spec/modules/transcription.md. Pure, without I/O.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import assert_never

from app.domain.layout import PageLayout
from app.domain.pages import FailedPage, MultiStaffPage
from app.domain.part_assignment import PartAssignment
from app.domain.sheet_survey import SheetSurvey
from app.domain.staff_mapping import staff_mapping_from_readings
from app.domain.staff_readings import StaffReading
from app.domain.survey_application import (
    layout_choice_from_survey,
    part_assignment_with_survey,
    survey_fits_assignment,
)
from app.domain.voice_assignment import part_assignment_from_mapping
from app.llm.transcription.voiced_output_schema import VoicedPageOutput
from app.llm.transcription.voiced_page_conversion import multi_staff_page_from_voiced_output
from app.llm.transcription.voiced_staff_readings import staff_readings_from_output


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadSheetPage:
    """A page with its AI answer, before its staves are assigned to parts.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        output: The validated AI output. Left out of `repr`, so sheet contents never end up
            in a log.
        page_layout: The layout the page was read with; its braces help to assign parts.
    """

    page_number: int
    output: VoicedPageOutput = field(repr=False)
    page_layout: PageLayout | None


def staff_readings_of_pages(
    pages: Sequence[ReadSheetPage | FailedPage],
) -> tuple[StaffReading, ...]:
    """Summarise every staff of the read pages; failed pages have none."""
    return tuple(
        reading
        for page in pages
        if isinstance(page, ReadSheetPage)
        for reading in staff_readings_from_output(
            output=page.output, page_number=page.page_number, page_layout=page.page_layout
        )
    )


def part_assignment_for_pages(
    pages: Sequence[ReadSheetPage | FailedPage], *, survey: SheetSurvey | None = None
) -> PartAssignment:
    """Decide the parts of a sheet from the staves of all its read pages.

    With a survey that fits the sheet, its staves with two performers are split into two parts
    and the parts take their names, voices and instruments from it.
    """
    mapping = staff_mapping_from_readings(staff_readings_of_pages(pages))
    part_assignment = part_assignment_from_mapping(mapping=mapping)
    if survey is None:
        return part_assignment
    if survey_fits_assignment(survey=survey, part_assignment=part_assignment):
        choice = layout_choice_from_survey(survey=survey)
        part_assignment = part_assignment_from_mapping(mapping=mapping, choice=choice)
    return part_assignment_with_survey(part_assignment=part_assignment, survey=survey)


def converted_pages(
    *, pages: Sequence[ReadSheetPage | FailedPage], part_assignment: PartAssignment
) -> tuple[MultiStaffPage | FailedPage, ...]:
    """Convert each read page with the sheet's assignment; failed pages stay as they are."""
    return tuple(_converted_page(page=page, part_assignment=part_assignment) for page in pages)


def _converted_page(
    *, page: ReadSheetPage | FailedPage, part_assignment: PartAssignment
) -> MultiStaffPage | FailedPage:
    match page:
        case ReadSheetPage():
            return multi_staff_page_from_voiced_output(
                output=page.output,
                page_number=page.page_number,
                part_assignment=part_assignment,
            )
        case FailedPage():
            return page
        case _:
            assert_never(page)

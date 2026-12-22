"""Turn the AI outputs of a sheet's pages into its score.

This is the one way from read pages to a score: the worker, the page retry and the evaluation
runner all take it.

Which part a staff belongs to depends on the whole sheet, so parts are assigned only after all
pages are read. See "Assembly of voices into parts" in
docs/spec/modules/transcription.md. Pure, without I/O.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import assert_never

from app.domain.layout import PageLayout
from app.domain.pages import FailedPage, MultiStaffPage
from app.domain.part_assignment import PartAssignment
from app.domain.reading_choice import ReadingChoice
from app.domain.reading_choice_application import (
    choice_for_reading,
    layout_choice_from_reading_choice,
    part_assignment_with_reading_choice,
    reading_choice_fits_assignment,
    score_with_reading_choice_metadata,
)
from app.domain.review.pre_correction import PreCorrection, pre_correct_bars
from app.domain.score.score import Score
from app.domain.sheet_survey import SheetSurvey
from app.domain.staff_mapping import StaffMapping, staff_mapping_from_readings
from app.domain.staff_readings import StaffReading
from app.domain.survey_application import (
    layout_choice_from_survey,
    part_assignment_with_survey,
    score_with_survey_metadata,
    survey_fits_assignment,
)
from app.domain.voice_assembly import assemble_score_from_voiced_pages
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


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetKnowledge:
    """What is known about a sheet before its pages were read.

    Attributes:
        survey: What the sheet survey found, if it worked.
        choice: What the user confirmed, if the sheet was checked first. It wins.
    """

    survey: SheetSurvey | None = None
    choice: ReadingChoice | None = None


def part_assignment_for_pages(
    pages: Sequence[ReadSheetPage | FailedPage], *, knowledge: SheetKnowledge | None = None
) -> PartAssignment:
    """Decide the parts of a sheet from the staves of all its read pages.

    A confirmed choice that fits the sheet says which staves are split, joined or skipped and
    names the parts. Without one, a survey that fits the sheet splits its staves with two
    performers and names the parts.
    """
    mapping = staff_mapping_from_readings(staff_readings_of_pages(pages))
    part_assignment = part_assignment_from_mapping(mapping=mapping)
    known = knowledge or SheetKnowledge()
    if known.choice is not None:
        return _assignment_with_choice(
            mapping=mapping, part_assignment=part_assignment, choice=known.choice
        )
    if known.survey is not None:
        return _assignment_with_survey(
            mapping=mapping, part_assignment=part_assignment, survey=known.survey
        )
    return part_assignment


def _assignment_with_choice(
    *, mapping: StaffMapping, part_assignment: PartAssignment, choice: ReadingChoice
) -> PartAssignment:
    if reading_choice_fits_assignment(choice=choice, part_assignment=part_assignment):
        layout_choice = layout_choice_from_reading_choice(choice=choice)
        part_assignment = part_assignment_from_mapping(mapping=mapping, choice=layout_choice)
    return part_assignment_with_reading_choice(part_assignment=part_assignment, choice=choice)


def _assignment_with_survey(
    *, mapping: StaffMapping, part_assignment: PartAssignment, survey: SheetSurvey
) -> PartAssignment:
    if survey_fits_assignment(survey=survey, part_assignment=part_assignment):
        layout_choice = layout_choice_from_survey(survey=survey)
        part_assignment = part_assignment_from_mapping(mapping=mapping, choice=layout_choice)
    return part_assignment_with_survey(part_assignment=part_assignment, survey=survey)


def fitting_reading_choice(
    pages: Sequence[ReadSheetPage | FailedPage], *, choice: ReadingChoice | None
) -> ReadingChoice | None:
    """Return the choice the pages can be read with, now that they show what the sheet holds."""
    part_assignment = part_assignment_for_pages(pages, knowledge=SheetKnowledge(choice=choice))
    return choice_for_reading(choice=choice, part_assignment=part_assignment)


def score_from_read_pages(
    pages: Sequence[ReadSheetPage | FailedPage],
    *,
    part_assignment: PartAssignment,
    knowledge: SheetKnowledge,
) -> PreCorrection:
    """Assemble the score of a sheet and correct the bars that do not add up.

    Args:
        pages: Every page of the sheet, read or failed, at least one of them with a measure.
        part_assignment: The parts of the sheet and the part of every staff on the pages.
        knowledge: The sheet's survey and confirmed choice; they give title and composer.
    """
    score = assemble_score_from_voiced_pages(
        pages=converted_pages(pages), part_assignment=part_assignment
    )
    return pre_correct_bars(_score_with_known_metadata(score=score, knowledge=knowledge))


def _score_with_known_metadata(*, score: Score, knowledge: SheetKnowledge) -> Score:
    """Take title, composer and date from the confirmed choice, or else from the survey."""
    if knowledge.choice is not None:
        return score_with_reading_choice_metadata(score=score, choice=knowledge.choice)
    if knowledge.survey is not None:
        return score_with_survey_metadata(score=score, survey=knowledge.survey)
    return score


def converted_pages(
    pages: Sequence[ReadSheetPage | FailedPage],
) -> tuple[MultiStaffPage | FailedPage, ...]:
    """Convert each read page; failed pages stay as they are."""
    return tuple(_converted_page(page) for page in pages)


def _converted_page(page: ReadSheetPage | FailedPage) -> MultiStaffPage | FailedPage:
    match page:
        case ReadSheetPage():
            return multi_staff_page_from_voiced_output(
                output=page.output, page_number=page.page_number
            )
        case FailedPage():
            return page
        case _:
            assert_never(page)

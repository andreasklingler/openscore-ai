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

from app.domain.assembly.split_bars import join_split_bars
from app.domain.assembly.voice_assembly import assemble_score_from_voiced_pages
from app.domain.parts.assignment.reading_choice_application import choice_for_reading
from app.domain.parts.assignment.sheet_description import (
    SheetDescription,
    description_fits_assignment,
    description_from_reading_choice,
    description_from_survey,
    part_assignment_with_description,
    score_with_description_metadata,
)
from app.domain.parts.assignment.voice_assignment import part_assignment_from_mapping
from app.domain.parts.mapping.staff_mapping import staff_mapping_from_readings
from app.domain.parts.model.part_assignment import PartAssignment
from app.domain.parts.model.staff_readings import StaffReading
from app.domain.review.corrections.automatic.pre_correction import PreCorrection, pre_correct_bars
from app.domain.score.model.score import Score
from app.domain.sheet.layout import PageLayout
from app.domain.sheet.pages import FailedPage, MultiStaffPage
from app.domain.sheet.reading_choice import ReadingChoice
from app.domain.sheet.sheet_survey import LyricsLanguage, SheetSurvey
from app.llm.transcription.conversion.reading_format import (
    PageReading,
    multi_staff_page_from_reading,
    notes_of_reading,
)
from app.llm.transcription.conversion.voiced_staff_readings import staff_readings_from_output
from app.llm.transcription.lyrics.lyrics_conversion import page_with_lyrics
from app.llm.transcription.lyrics.lyrics_output_schema import LyricsPageOutput


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadSheetPage:
    """A page with its AI answer, before its staves are assigned to parts.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        output: The validated AI output. Left out of `repr`, so sheet contents never end up
            in a log.
        page_layout: The layout the page was read with; its braces help to assign parts.
        lyrics: The sung words of the page, if they were read. Left out of `repr` too.
    """

    page_number: int
    output: PageReading = field(repr=False)
    page_layout: PageLayout | None
    lyrics: LyricsPageOutput | None = field(default=None, repr=False)


def staff_readings_of_pages(
    pages: Sequence[ReadSheetPage | FailedPage],
) -> tuple[StaffReading, ...]:
    """Summarise every staff of the read pages; failed pages have none."""
    readings: list[StaffReading] = []
    for page in pages:
        if isinstance(page, ReadSheetPage):
            readings.extend(
                staff_readings_from_output(
                    output=notes_of_reading(page.output),
                    page_number=page.page_number,
                    page_layout=page.page_layout,
                )
            )
    return tuple(readings)


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetKnowledge:
    """What is known about a sheet before its pages were read.

    Attributes:
        survey: What the sheet survey found, if it worked.
        choice: What the user confirmed, if the sheet was checked first. It wins.
    """

    survey: SheetSurvey | None = None
    choice: ReadingChoice | None = None

    def description(self) -> SheetDescription | None:
        """What is said to be on the sheet: the confirmed choice, or else the survey's guess."""
        if self.choice is not None:
            return description_from_reading_choice(choice=self.choice)
        if self.survey is not None:
            return description_from_survey(survey=self.survey)
        return None

    def lyrics_language(self) -> LyricsLanguage | None:
        """The language of the words: as confirmed, or else as the survey saw it."""
        if self.choice is not None:
            return self.choice.lyrics_language
        if self.survey is not None:
            return self.survey.features.lyrics_language
        return None


NOTHING_KNOWN = SheetKnowledge()


def part_assignment_for_pages(
    pages: Sequence[ReadSheetPage | FailedPage], *, knowledge: SheetKnowledge = NOTHING_KNOWN
) -> PartAssignment:
    """Decide the parts of a sheet from the staves of all its read pages.

    A confirmed choice, or else the survey, splits, joins or skips staves and names the parts,
    if it fits the sheet. See `app.domain.parts.assignment.sheet_description`.
    """
    mapping = staff_mapping_from_readings(staff_readings_of_pages(pages))
    part_assignment = part_assignment_from_mapping(mapping=mapping)
    description = knowledge.description()
    if description is None:
        return part_assignment
    if description_fits_assignment(description=description, part_assignment=part_assignment):
        part_assignment = part_assignment_from_mapping(
            mapping=mapping, choice=description.layout_choice
        )
    return part_assignment_with_description(
        part_assignment=part_assignment, description=description
    )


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
    score_of_whole_bars = join_split_bars(score)
    return pre_correct_bars(
        _score_with_known_metadata(score=score_of_whole_bars, knowledge=knowledge)
    )


def _score_with_known_metadata(*, score: Score, knowledge: SheetKnowledge) -> Score:
    """Take title, composer and date from the confirmed choice, or else from the survey."""
    description = knowledge.description()
    if description is None:
        return score
    return score_with_description_metadata(score=score, description=description)


def _page_from_reading(read_page: ReadSheetPage) -> MultiStaffPage:
    page = multi_staff_page_from_reading(
        reading=read_page.output, page_number=read_page.page_number
    )
    if read_page.lyrics is None:
        return page
    notes = notes_of_reading(read_page.output)
    return page_with_lyrics(page=page, notes=notes, lyrics=read_page.lyrics)


def converted_pages(
    pages: Sequence[ReadSheetPage | FailedPage],
) -> tuple[MultiStaffPage | FailedPage, ...]:
    """Convert each read page; failed pages stay as they are."""
    return tuple(_converted_page(page) for page in pages)


def _converted_page(page: ReadSheetPage | FailedPage) -> MultiStaffPage | FailedPage:
    match page:
        case ReadSheetPage():
            return _page_from_reading(page)
        case FailedPage():
            return page
        case _:
            assert_never(page)

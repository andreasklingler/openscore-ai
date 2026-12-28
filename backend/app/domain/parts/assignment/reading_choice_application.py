"""Decide whether the user's confirmed reading choice is sent to the AI with a page.

See "Reading choice" in docs/spec/modules/survey.md. What the choice says about the parts is in
`app.domain.parts.assignment.sheet_description`. Pure domain code without I/O.
"""

from app.domain.parts.model.part_assignment import PartAssignment, SurveyNotice
from app.domain.sheet.layout import PageLayout
from app.domain.sheet.reading_choice import ReadingChoice


def choice_to_send(*, choice: ReadingChoice | None) -> ReadingChoice | None:
    """Return the choice only if the reading needs it, which is when it skips a staff.

    The part names are applied to the score without the AI, and sending them alone did not
    make the reading better in a test on a real page.
    """
    skips_a_staff = choice is not None and any(staff.is_skipped for staff in choice.staves)
    return choice if skips_a_staff else None


def choice_for_page(
    *, choice: ReadingChoice | None, page_layout: PageLayout | None
) -> ReadingChoice | None:
    """Return the choice to send with one page, or None to read all of the page.

    A staff can only be told apart by its place in its system, so a choice is sent only when
    every system found on the page shows as many staves as the choice lists.
    """
    if choice is None or page_layout is None or len(page_layout.systems) == 0:
        return None
    if any(len(system.staves) != len(choice.staves) for system in page_layout.systems):
        return None
    return choice


def choice_for_reading(
    *, choice: ReadingChoice | None, part_assignment: PartAssignment
) -> ReadingChoice | None:
    """Return the choice the pages of a sheet with this assignment are to be read with.

    A choice that did not fit the sheet is not used: the staves it skips are parts of the score
    then, so their notes must be read.
    """
    if part_assignment.survey_notice is SurveyNotice.CHOICE_STAFF_COUNT_DIFFERS:
        return None
    return choice_to_send(choice=choice)

"""Review issues: doubtful places in a score, each with what the user can do about it."""

from dataclasses import dataclass
from enum import StrEnum
from typing import assert_never

from app.domain.review.model.edits.bar_edit_types import RestoreReadEvents, SetPrintedKeySignature
from app.domain.review.model.edits.note_edit_types import KeepAsRead
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.issue_id import (
    ISSUE_ID_SEPARATOR,
    WHOLE_SCORE_SUBJECT,
    IssueId,
    page_subject,
    require_valid_check_name,
    require_valid_finding_key,
)
from app.domain.score.basics.element_id import ElementId, require_valid_element_id
from app.domain.score.basics.provenance import FIRST_PAGE_NUMBER, BoundingBox
from app.domain.score.basics.score_position import ScorePosition
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_not_empty,
)


class IssueLevel(StrEnum):
    """What an issue is about: a page, one element (note, rest), a measure, a part or the score."""

    PAGE = "page"
    ELEMENT = "element"
    MEASURE = "measure"
    PART = "part"
    SCORE = "score"


PITCH_DOUBT_CHECK_NAMES = frozenset({"low_confidence", "note_head_position", "writer_habit"})
"""The checks that only say a note was hard to read, not that it breaks a rule."""

BROKEN_WORDS_CHECK_NAME = "broken_words"
SLURRED_SYLLABLE_CHECK_NAME = "slurred_syllable"
ODD_DYNAMIC_CHECK_NAME = "odd_dynamic"

MARK_CHECK_NAMES = frozenset(
    {BROKEN_WORDS_CHECK_NAME, SLURRED_SYLLABLE_CHECK_NAME, ODD_DYNAMIC_CHECK_NAME}
)
"""The checks about words and marks beside the notes. Only the user settles their cases."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SuggestedFix:
    """A change the user can accept with one click.

    Attributes:
        description: The change in words for the user, e.g. `Change to F#4, quarter`.
        edits: One or more edits, applied together and in order.
    """

    description: str
    edits: tuple[ScoreEdit, ...]

    def __post_init__(self) -> None:
        """Check that there is a description and at least one edit."""
        require_not_empty(field_name="description", values=self.description)
        require_not_empty(field_name="edits", values=self.edits)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetryPage:
    """Read a page again: the action for a page that could not be read.

    Attributes:
        page_number: The page to read again, counted from 1.
    """

    page_number: int

    def __post_init__(self) -> None:
        """Check that the page number is counted from 1."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )


def _is_undo(fix: SuggestedFix) -> bool:
    """A fix that only puts back what was read."""
    return len(fix.edits) == 1 and isinstance(
        fix.edits[0], RestoreReadEvents | SetPrintedKeySignature | KeepAsRead
    )


type SuggestedAction = SuggestedFix | RetryPage
"""What the user can do about an issue besides keeping it. Matched with `assert_never`."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetPlace:
    """Where a part sheet has the passage an issue is about, to show it beside the score's page.

    Attributes:
        source_number: The part sheet within the job.
        file_name: The sheet's file name.
        page_number: The page of the sheet, counted from 1.
        bounding_box: Where on that page.
    """

    source_number: int
    file_name: str
    page_number: int
    bounding_box: BoundingBox


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewIssue:
    """A doubtful place in a score, found by a review layer.

    Issues are never stored: every check run builds them again, and a stored decision finds its
    issue by `issue_id`.

    Attributes:
        issue_id: Stable id from check name, subject and finding key; build it with
            `issue_id_for_element`, `issue_id_for_page` or `issue_id_for_score`.
        check_name: The check that found the issue, e.g. `tie_target`.
        level: What the issue is about.
        target_id: The one element the issue is about. Required for element, measure and part
            issues; `None` for page and score issues.
        page_number: The page to show the issue on, if it applies.
        position: The point in time to show the issue at, if it applies.
        message: English text for the user. Never contains AI output verbatim.
        suggested_action: What the user can do besides keeping the issue, if anything. Page
            issues can only offer `RetryPage`, and only page issues can offer it.
        other_fixes: Further fixes to choose from instead of the suggested one, best first.
            Only with a `SuggestedFix` as suggested action.
        is_pre_corrected: Whether the score was already corrected before the review. Keeping
            the issue then keeps the correction, and every offered fix replaces it.
        part_sheet_place: For a difference to a part sheet, where that sheet has the passage.
        is_settled: The app has closed the issue without changing the score, for example a
            tie between two pitches, which is never exported. The screen lists it with the
            automatic corrections.
    """

    issue_id: IssueId
    check_name: str
    level: IssueLevel
    target_id: ElementId | None = None
    page_number: int | None = None
    position: ScorePosition | None = None
    message: str
    suggested_action: SuggestedAction | None = None
    other_fixes: tuple[SuggestedFix, ...] = ()
    is_pre_corrected: bool = False
    part_sheet_place: PartSheetPlace | None = None
    is_settled: bool = False

    @property
    def is_handled_automatically(self) -> bool:
        """Whether the app has dealt with it already, so it is not a case to decide."""
        return self.is_pre_corrected or self.is_settled

    def undo_fix_index(self) -> int | None:
        """Which offered fix takes back the automatic correction, if there is one."""
        if not self.is_pre_corrected:
            return None
        return next(
            (index for index, fix in enumerate(self.offered_fixes()) if _is_undo(fix)), None
        )

    def offered_fixes(self) -> tuple[SuggestedFix, ...]:
        """The fixes the user can choose from, the suggested one first."""
        if not isinstance(self.suggested_action, SuggestedFix):
            return ()
        return (self.suggested_action, *self.other_fixes)

    def __post_init__(self) -> None:
        """Check the fields, that they fit the level, and that the id matches them."""
        require_valid_check_name(self.check_name)
        require_not_empty(field_name="message", values=self.message)
        if self.target_id is not None:
            require_valid_element_id(self.target_id)
        if self.page_number is not None:
            require_at_least(
                field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
            )
        if self.other_fixes and not isinstance(self.suggested_action, SuggestedFix):
            message = "other fixes need a suggested fix to be alternatives to"
            raise InvalidDomainValueError(message)
        subject = self._subject_fitting_the_level()
        self._require_issue_id_matching(subject)

    def _subject_fitting_the_level(self) -> str:
        """Check that the fields fit the level and return the subject part of the issue id."""
        match self.level:
            case IssueLevel.PAGE:
                return self._page_issue_subject()
            case IssueLevel.ELEMENT | IssueLevel.MEASURE | IssueLevel.PART:
                return self._target_issue_subject()
            case IssueLevel.SCORE:
                self._require_no_target()
                self._require_no_page_retry()
                return WHOLE_SCORE_SUBJECT
            case _:
                assert_never(self.level)

    def _page_issue_subject(self) -> str:
        self._require_no_target()
        if isinstance(self.suggested_action, SuggestedFix):
            message = "a page issue can only offer a page retry, not a suggested fix"
            raise InvalidDomainValueError(message)
        if self.page_number is None:
            message = "a page issue needs a page number"
            raise InvalidDomainValueError(message)
        return page_subject(self.page_number)

    def _target_issue_subject(self) -> str:
        self._require_no_page_retry()
        if self.target_id is None:
            message = f"a {self.level} issue needs a target id"
            raise InvalidDomainValueError(message)
        return self.target_id

    def _require_no_target(self) -> None:
        if self.target_id is not None:
            message = f"a {self.level} issue has no target id, got {self.target_id!r}"
            raise InvalidDomainValueError(message)

    def _require_no_page_retry(self) -> None:
        if isinstance(self.suggested_action, RetryPage):
            message = f"only page issues can offer a page retry, not a {self.level} issue"
            raise InvalidDomainValueError(message)

    def _require_issue_id_matching(self, subject: str) -> None:
        """Decisions find issues by id alone, so the id must name this check and subject."""
        expected_prefix = ISSUE_ID_SEPARATOR.join((self.check_name, subject, ""))
        if not self.issue_id.startswith(expected_prefix):
            message = (
                f"issue id must start with {expected_prefix!r}, got {self.issue_id!r}; "
                "build it with an issue_id_for_* function"
            )
            raise InvalidDomainValueError(message)
        finding_key = self.issue_id.removeprefix(expected_prefix)
        require_valid_finding_key(finding_key)


def count_coloured_notes(open_issues: tuple[ReviewIssue, ...]) -> int:
    """How many notes the review screen colours as doubtful; one note can have several issues."""
    coloured_note_ids = {
        issue.target_id
        for issue in open_issues
        if issue.level is IssueLevel.ELEMENT and not issue.is_handled_automatically
    }
    return len(coloured_note_ids)

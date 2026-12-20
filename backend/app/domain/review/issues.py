"""Review issues: doubtful places in a score, each with what the user can do about it."""

from dataclasses import dataclass
from enum import StrEnum
from typing import assert_never

from app.domain.review.edits import ScoreEdit
from app.domain.review.issue_id import ISSUE_ID_SEPARATOR, IssueId
from app.domain.score.element_id import ElementId, require_valid_element_id
from app.domain.score.provenance import FIRST_PAGE_NUMBER
from app.domain.score.score_position import ScorePosition
from app.domain.validation import InvalidDomainValueError, require_at_least, require_not_empty


class IssueLevel(StrEnum):
    """What an issue is about, from a whole page down to a single note or rest."""

    PAGE = "page"
    ELEMENT = "element"
    MEASURE = "measure"
    PART = "part"
    SCORE = "score"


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


type SuggestedAction = SuggestedFix | RetryPage
"""What the user can do about an issue besides keeping it. Matched with `assert_never`."""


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
    """

    issue_id: IssueId
    check_name: str
    level: IssueLevel
    target_id: ElementId | None = None
    page_number: int | None = None
    position: ScorePosition | None = None
    message: str
    suggested_action: SuggestedAction | None = None

    def __post_init__(self) -> None:
        """Check the id, the message, the page number and that the fields fit the level."""
        self._require_issue_id_from_check_name()
        require_not_empty(field_name="message", values=self.message)
        if self.target_id is not None:
            require_valid_element_id(self.target_id)
        if self.page_number is not None:
            require_at_least(
                field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
            )
        self._require_fields_fitting_the_level()

    def _require_issue_id_from_check_name(self) -> None:
        """The id starts with the check name, so an id never claims another check's finding."""
        expected_prefix = f"{self.check_name}{ISSUE_ID_SEPARATOR}"
        if not self.issue_id.startswith(expected_prefix):
            message = (
                f"issue id must start with {expected_prefix!r}, got {self.issue_id!r}; "
                "build it with an issue_id_for_* function"
            )
            raise InvalidDomainValueError(message)

    def _require_fields_fitting_the_level(self) -> None:
        match self.level:
            case IssueLevel.PAGE:
                self._require_page_issue_fields()
            case IssueLevel.ELEMENT | IssueLevel.MEASURE | IssueLevel.PART:
                self._require_target_issue_fields()
            case IssueLevel.SCORE:
                self._require_no_target()
                self._require_no_page_retry()
            case _:
                assert_never(self.level)

    def _require_page_issue_fields(self) -> None:
        self._require_no_target()
        if self.page_number is None:
            message = "a page issue needs a page number"
            raise InvalidDomainValueError(message)
        if isinstance(self.suggested_action, SuggestedFix):
            message = "a page issue can only offer a page retry, not a suggested fix"
            raise InvalidDomainValueError(message)

    def _require_target_issue_fields(self) -> None:
        if self.target_id is None:
            message = f"a {self.level} issue needs a target id"
            raise InvalidDomainValueError(message)
        self._require_no_page_retry()

    def _require_no_target(self) -> None:
        if self.target_id is not None:
            message = f"a {self.level} issue has no target id, got {self.target_id!r}"
            raise InvalidDomainValueError(message)

    def _require_no_page_retry(self) -> None:
        if isinstance(self.suggested_action, RetryPage):
            message = f"only page issues can offer a page retry, not a {self.level} issue"
            raise InvalidDomainValueError(message)

"""The user's decision on one review issue."""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.review.issue_id import IssueId


class DecisionKind(StrEnum):
    """What the user decided about an issue."""

    ACCEPT = "accept"
    """Apply the issue's suggested fix."""

    KEEP = "keep"
    """Keep the score as transcribed and hide the issue for good."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewDecision:
    """A decision on one issue. Decisions are final in v1.

    Attributes:
        issue_id: The issue decided on.
        kind: Accept the suggested fix, or keep the score as it is.
    """

    issue_id: IssueId
    kind: DecisionKind

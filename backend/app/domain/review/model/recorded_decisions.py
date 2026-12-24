"""Stored review decisions: what the user decided on which issue, on which score version.

A decision on an element, measure or part issue is final in v1. An accepted decision keeps the
exact edits that were applied, so a page retry can replay what the user accepted instead of
working the fix out again.
"""

from dataclasses import dataclass
from typing import assert_never

from app.domain.jobs.job import (
    JobId,
)
from app.domain.jobs.score_versions import (
    ScoreVersion,
    next_score_version,
)
from app.domain.review.model.decisions import (
    DecisionKind,
)
from app.domain.review.model.edits import (
    ScoreEdit,
)
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordedDecision:
    """One decision of the user, as it is stored.

    Attributes:
        job_id: The job whose review it belongs to.
        issue_id: The issue decided on.
        kind: Accept the suggested fix, or keep the score as it is.
        seen_score_version: The score version the user was looking at.
        produced_score_version: The version the accepted fix was saved as: the one after
            `seen_score_version`. `None` for keep.
        accepted_edits: The edits that were applied, in order. Empty for keep.
    """

    job_id: JobId
    issue_id: IssueId
    kind: DecisionKind
    seen_score_version: ScoreVersion
    produced_score_version: ScoreVersion | None
    accepted_edits: tuple[ScoreEdit, ...]

    def __post_init__(self) -> None:
        """Check that an accept has a produced version and edits, and a keep has neither."""
        match self.kind:
            case DecisionKind.ACCEPT:
                self._require_accept_fields()
            case DecisionKind.KEEP:
                self._require_keep_fields()
            case _:
                assert_never(self.kind)

    def _require_accept_fields(self) -> None:
        expected_version = next_score_version(self.seen_score_version)
        if self.produced_score_version != expected_version:
            message = (
                f"an accept produces version {expected_version}, got {self.produced_score_version}"
            )
            raise InvalidDomainValueError(message)
        if not self.accepted_edits:
            message = "an accept stores the edits it applied"
            raise InvalidDomainValueError(message)

    def _require_keep_fields(self) -> None:
        if self.produced_score_version is not None or self.accepted_edits:
            message = "a keep changes nothing, so it has no produced version and no edits"
            raise InvalidDomainValueError(message)


def decided_issue_ids(decisions: tuple[RecordedDecision, ...]) -> frozenset[IssueId]:
    """Return the ids of the issues that have a decision, which the review hides."""
    return frozenset(decision.issue_id for decision in decisions)


def accepted_issue_ids(decisions: tuple[RecordedDecision, ...]) -> frozenset[IssueId]:
    """The issues whose fix the user accepted."""
    return frozenset(
        decision.issue_id for decision in decisions if decision.kind is DecisionKind.ACCEPT
    )

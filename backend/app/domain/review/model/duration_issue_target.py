"""Which voice of which bar a measure duration issue is about, read from its issue id."""

from dataclasses import dataclass

from app.domain.review.model.issue_id import (
    IssueId,
    is_issue_of_check,
    parts_of_issue_id,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
)

MEASURE_DURATION_CHECK_NAME = "measure_duration"


@dataclass(frozen=True, slots=True, kw_only=True)
class DurationIssueTarget:
    """The voice of a bar that a measure duration issue is about."""

    measure_id: ElementId
    voice_number: int


def duration_issue_target(issue_id: IssueId) -> DurationIssueTarget | None:
    """Return the voice a measure duration issue is about, or None for another check's issue."""
    if not is_issue_of_check(issue_id=issue_id, check_name=MEASURE_DURATION_CHECK_NAME):
        return None
    parts = parts_of_issue_id(issue_id)
    return DurationIssueTarget(
        measure_id=element_id_from_text(parts.subject), voice_number=int(parts.finding_key)
    )

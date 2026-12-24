"""Check: the first measure of each part must print a time signature and a clef.

Without them, note lengths and pitches cannot be checked until one is printed. Other checks skip
measures with nothing in force, so this check reports the gap once.
"""

from app.domain.review.model.issue_id import (
    issue_id_for_element,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
)
from app.domain.review.rule_checks.basics.check_context import (
    CheckContext,
)
from app.domain.score.basics.score_position import (
    MEASURE_START,
    ScorePosition,
)
from app.domain.score.model.measure import (
    Measure,
)

MISSING_START_SIGNATURES_CHECK_NAME = "missing_start_signatures"
MISSING_TIME_FINDING_KEY = "time"
MISSING_CLEF_FINDING_KEY = "clef"

_MISSING_TIME_MESSAGE = (
    "The first measure has no time signature, so the length of the measures cannot be checked "
    "until one is printed."
)
_MISSING_CLEF_MESSAGE = (
    "The first measure has no clef, so the pitches cannot be checked until one is printed."
)


def check_missing_start_signatures(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find parts whose first measure prints no time signature or no clef.

    A clef is missing when a staff that the first measure's voices are written on has no
    printed clef. A staff whose first notes come in a later measure is not checked here, so
    v1 does not report it if it never gets a clef. No fix is offered: the user adds the sign by
    hand.

    Args:
        context: The score, settings and views to check.

    Returns:
        Up to two measure issues per part, on its first measure, with finding key `time` or
        `clef`.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        first_measure = part_views.part.measures[0]
        if first_measure.printed_time_signature is None:
            time_issue = _missing_sign_issue(
                measure=first_measure,
                finding_key=MISSING_TIME_FINDING_KEY,
                message=_MISSING_TIME_MESSAGE,
            )
            issues.append(time_issue)
        if _has_staff_without_printed_clef(first_measure):
            clef_issue = _missing_sign_issue(
                measure=first_measure,
                finding_key=MISSING_CLEF_FINDING_KEY,
                message=_MISSING_CLEF_MESSAGE,
            )
            issues.append(clef_issue)
    return tuple(issues)


def _has_staff_without_printed_clef(measure: Measure) -> bool:
    staves_with_voices = {voice.staff_number for voice in measure.voices}
    staves_with_clefs = {staff_clef.staff_number for staff_clef in measure.printed_clefs}
    staves_without_clef = staves_with_voices - staves_with_clefs
    return len(staves_without_clef) > 0


def _missing_sign_issue(*, measure: Measure, finding_key: str, message: str) -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name=MISSING_START_SIGNATURES_CHECK_NAME,
        target_id=measure.element_id,
        finding_key=finding_key,
    )
    measure_start = ScorePosition(measure_index=measure.index, offset=MEASURE_START)
    return ReviewIssue(
        issue_id=issue_id,
        check_name=MISSING_START_SIGNATURES_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=measure_start,
        message=message,
    )

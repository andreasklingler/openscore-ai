"""Check: every D.C., D.S. and "To Coda" has the sign it needs.

A missing sign is most likely one the reading missed. The playing ignores the instruction then.
"""

from collections.abc import Sequence

from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext
from app.domain.score.basics.score_position import ScorePosition
from app.domain.score.marks.directions import MEASURE_START
from app.domain.score.marks.jumps import (
    AL_CODA_INSTRUCTIONS,
    AL_FINE_INSTRUCTIONS,
    JumpInstruction,
    JumpMarks,
)
from app.domain.score.views.playback_order import jump_marks_of_parts, jump_target

JUMP_TARGETS_CHECK_NAME = "jump_targets"


def check_jump_targets(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find jump instructions whose segno, coda or Fine is missing.

    Args:
        context: The score, settings and views to check.

    Returns:
        One measure issue per missing sign, on the first part. No fix is suggested.
    """
    jumps = jump_marks_of_parts(context.score.parts)
    measures = context.score.parts[0].measures
    issues: list[ReviewIssue] = []
    for measure_index, measure in enumerate(measures):
        for message in _missing_sign_messages(jumps=jumps, measure_index=measure_index):
            issue = ReviewIssue(
                issue_id=issue_id_for_element(
                    check_name=JUMP_TARGETS_CHECK_NAME,
                    target_id=measure.element_id,
                    finding_key=message,
                ),
                check_name=JUMP_TARGETS_CHECK_NAME,
                level=IssueLevel.MEASURE,
                target_id=measure.element_id,
                page_number=measure.provenance.page_number,
                position=ScorePosition(measure_index=measure_index, offset=MEASURE_START),
                message=message,
                suggested_action=None,
            )
            issues.append(issue)
    return tuple(issues)


def _missing_sign_messages(*, jumps: Sequence[JumpMarks], measure_index: int) -> list[str]:
    """What the signs of one bar point to must exist."""
    marks = jumps[measure_index]
    has_coda_ahead = any(later.starts_coda for later in jumps[measure_index + 1 :])
    messages: list[str] = []
    if marks.leaves_for_coda and not has_coda_ahead:
        messages.append('"To Coda" has no coda after it.')
    if marks.jump is not None:
        jumps_until_here = jumps[: measure_index + 1]
        target = jump_target(instruction=marks.jump, jumps=jumps_until_here)
        messages.extend(_jump_messages(instruction=marks.jump, jumps=jumps, target=target))
    return messages


def _jump_messages(
    *, instruction: JumpInstruction, jumps: Sequence[JumpMarks], target: int | None
) -> list[str]:
    """A D.C. or D.S. needs its segno, and the coda or Fine that it names."""
    if target is None:
        return ["D.S. has no segno before it."]
    played_again = jumps[target:]
    has_coda = any(other.starts_coda for other in jumps)
    has_way_to_coda = any(other.leaves_for_coda for other in played_again)
    has_fine = any(other.ends_at_fine for other in played_again)
    is_coda_missing = instruction in AL_CODA_INSTRUCTIONS and not (has_coda and has_way_to_coda)
    is_fine_missing = instruction in AL_FINE_INSTRUCTIONS and not has_fine
    messages: list[str] = []
    if is_coda_missing:
        messages.append('The instruction names a coda, but no "To Coda" and coda lead there.')
    if is_fine_missing:
        messages.append('The instruction names "Fine", but none is marked where it plays.')
    return messages

"""Check: every D.C., D.S. and "To Coda" has the sign it needs.

A missing sign is most likely one the reading missed. The playing ignores the instruction then.
"""

from collections.abc import Sequence

from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.check_context import CheckContext
from app.domain.score.directions import MEASURE_START
from app.domain.score.jumps import DAL_SEGNO_INSTRUCTIONS, JumpInstruction, JumpMarks
from app.domain.score.score_position import ScorePosition
from app.domain.score.views.playback_order import jump_marks_of_parts

JUMP_TARGETS_CHECK_NAME = "jump_targets"

_AL_CODA_INSTRUCTIONS = frozenset(
    {JumpInstruction.DA_CAPO_AL_CODA, JumpInstruction.DAL_SEGNO_AL_CODA}
)
_AL_FINE_INSTRUCTIONS = frozenset(
    {JumpInstruction.DA_CAPO_AL_FINE, JumpInstruction.DAL_SEGNO_AL_FINE}
)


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
    marks = jumps[measure_index]
    has_coda_ahead = any(later.starts_coda for later in jumps[measure_index + 1 :])
    messages: list[str] = []
    if marks.leaves_for_coda and not has_coda_ahead:
        messages.append('"To Coda" has no coda after it.')
    if marks.jump is None:
        return messages
    if marks.jump in DAL_SEGNO_INSTRUCTIONS and not any(
        earlier.has_segno for earlier in jumps[: measure_index + 1]
    ):
        messages.append("D.S. has no segno before it.")
    if marks.jump in _AL_CODA_INSTRUCTIONS and not any(other.starts_coda for other in jumps):
        messages.append("The instruction names a coda, but none is marked.")
    if marks.jump in _AL_FINE_INSTRUCTIONS and not any(other.ends_at_fine for other in jumps):
        messages.append('The instruction names "Fine", but none is marked.')
    return messages

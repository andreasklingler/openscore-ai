"""The check for jump instructions without their sign."""

from dataclasses import replace

import pytest

from app.domain.review.rule_checks.basics.check_context import (
    build_check_context,
)
from app.domain.review.rule_checks.basics.settings import (
    RuleCheckSettings,
)
from app.domain.review.rule_checks.structure.jump_targets import (
    check_jump_targets,
)
from app.domain.score.marks.jumps import (
    JumpInstruction,
    JumpMarks,
)
from tests.support.sample_scores import score_with_a_short_middle_measure


@pytest.mark.parametrize(
    ("first", "last", "message_count"),
    [
        (JumpMarks(), JumpMarks(jump=JumpInstruction.DA_CAPO), 0),
        (JumpMarks(), JumpMarks(jump=JumpInstruction.DAL_SEGNO), 1),
        (JumpMarks(has_segno=True), JumpMarks(jump=JumpInstruction.DAL_SEGNO), 0),
        (
            JumpMarks(ends_at_fine=True),
            JumpMarks(has_segno=True, jump=JumpInstruction.DAL_SEGNO_AL_FINE),
            1,
        ),
        (JumpMarks(), JumpMarks(jump=JumpInstruction.DA_CAPO_AL_FINE), 1),
        (JumpMarks(leaves_for_coda=True), JumpMarks(jump=JumpInstruction.DA_CAPO_AL_CODA), 2),
        (JumpMarks(leaves_for_coda=True), JumpMarks(starts_coda=True), 0),
    ],
)
def test_a_missing_sign_is_flagged(first: JumpMarks, last: JumpMarks, message_count: int) -> None:
    score = score_with_a_short_middle_measure()
    [part] = score.parts
    measures = (
        replace(part.measures[0], jump_marks=first),
        *part.measures[1:-1],
        replace(part.measures[-1], jump_marks=last),
    )
    score = replace(score, parts=(replace(part, measures=measures),))

    context = build_check_context(
        score=score, settings=RuleCheckSettings(), failed_page_numbers=frozenset()
    )

    issues = check_jump_targets(context)

    assert len(issues) == message_count

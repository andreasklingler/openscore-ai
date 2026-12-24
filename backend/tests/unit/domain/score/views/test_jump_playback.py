"""The order of the measures with D.C., D.S., Fine, segno and coda."""

import pytest

from app.domain.score.marks.jumps import (
    JumpInstruction,
    JumpMarks,
)
from app.domain.score.marks.repeats import (
    RepeatMarks,
)
from app.domain.score.views.playback_order import (
    playback_order,
)

PLAIN = JumpMarks()
NO_REPEAT = RepeatMarks()
SEGNO = JumpMarks(has_segno=True)
CODA = JumpMarks(starts_coda=True)
TO_CODA = JumpMarks(leaves_for_coda=True)
FINE = JumpMarks(ends_at_fine=True)


def jump(instruction: JumpInstruction) -> JumpMarks:
    return JumpMarks(jump=instruction)


@pytest.mark.parametrize(
    ("jumps", "order"),
    [
        ([PLAIN, jump(JumpInstruction.DA_CAPO)], (0, 1, 0, 1)),
        ([PLAIN, FINE, jump(JumpInstruction.DA_CAPO_AL_FINE)], (0, 1, 2, 0, 1)),
        ([PLAIN, SEGNO, jump(JumpInstruction.DAL_SEGNO)], (0, 1, 2, 1, 2)),
        (
            [PLAIN, TO_CODA, jump(JumpInstruction.DA_CAPO_AL_CODA), CODA],
            (0, 1, 2, 0, 1, 3),
        ),
        # Every instruction is taken once.
        (
            [PLAIN, jump(JumpInstruction.DA_CAPO), PLAIN, jump(JumpInstruction.DA_CAPO)],
            (0, 1, 0, 1, 2, 3, 0, 1, 2, 3),
        ),
        # A D.S. goes back to the segno nearest before it.
        ([SEGNO, SEGNO, jump(JumpInstruction.DAL_SEGNO)], (0, 1, 2, 1, 2)),
        # A stray "To Coda" does not lead "al Fine" away, nor does "Fine" stop "al Coda".
        ([TO_CODA, FINE, jump(JumpInstruction.DA_CAPO_AL_FINE), CODA], (0, 1, 2, 0, 1)),
        ([FINE, TO_CODA, jump(JumpInstruction.DA_CAPO_AL_CODA), CODA], (0, 1, 2, 0, 1, 3)),
        # Without its segno the D.S. is ignored.
        ([PLAIN, jump(JumpInstruction.DAL_SEGNO)], (0, 1)),
        # A coda behind the "To Coda" is ignored, so nothing loops.
        ([CODA, TO_CODA, jump(JumpInstruction.DA_CAPO)], (0, 1, 2, 0, 1, 2)),
    ],
)
def test_jumps_are_taken_once(jumps: list[JumpMarks], order: tuple[int, ...]) -> None:
    repeats = [NO_REPEAT] * len(jumps)

    assert playback_order(repeats, jump_marks=jumps) == order


def test_repeats_are_played_before_the_jump_and_not_after_it() -> None:
    repeats = [NO_REPEAT, RepeatMarks(ends_repeat=True)]

    order = playback_order(repeats, jump_marks=[PLAIN, jump(JumpInstruction.DA_CAPO)])

    assert order == (0, 1, 0, 1, 0, 1)


def test_after_the_jump_only_the_last_ending_is_played() -> None:
    repeats = [
        NO_REPEAT,
        RepeatMarks(ending_numbers=(1,), ends_repeat=True),
        RepeatMarks(ending_numbers=(2,)),
        NO_REPEAT,
    ]
    jumps = [PLAIN, PLAIN, PLAIN, jump(JumpInstruction.DA_CAPO)]

    assert playback_order(repeats, jump_marks=jumps) == (0, 1, 0, 2, 3, 0, 2, 3)


def test_a_lone_ending_with_a_repeat_sign_is_still_played_after_the_jump() -> None:
    repeats = [NO_REPEAT, RepeatMarks(ending_numbers=(1,), ends_repeat=True), NO_REPEAT]
    jumps = [PLAIN, PLAIN, jump(JumpInstruction.DA_CAPO)]

    assert playback_order(repeats, jump_marks=jumps)[-3:] == (0, 1, 2)

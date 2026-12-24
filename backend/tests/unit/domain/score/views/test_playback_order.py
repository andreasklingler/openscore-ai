import pytest

from app.domain.score.marks.repeats import (
    RepeatMarks,
)
from app.domain.score.views.playback_order import (
    playback_order,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)

PLAIN = RepeatMarks()
START = RepeatMarks(starts_repeat=True)
END = RepeatMarks(ends_repeat=True)
FIRST_ENDING = RepeatMarks(ending_numbers=(1,), ends_repeat=True)
SECOND_ENDING = RepeatMarks(ending_numbers=(2,))


@pytest.mark.parametrize(
    ("marks", "expected_order"),
    [
        ([PLAIN, PLAIN], (0, 1)),
        # A stray second ending is played rather than lost.
        ([PLAIN, SECOND_ENDING, PLAIN], (0, 1, 2)),
        ([PLAIN, SECOND_ENDING, SECOND_ENDING, PLAIN], (0, 1, 2, 3)),
        ([PLAIN, END, PLAIN], (0, 1, 0, 1, 2)),
        ([PLAIN, START, END, PLAIN], (0, 1, 2, 1, 2, 3)),
        ([END, END], (0, 0, 1, 1)),
        ([START, PLAIN, FIRST_ENDING, SECOND_ENDING, PLAIN], (0, 1, 2, 0, 1, 3, 4)),
        (
            [PLAIN, FIRST_ENDING, SECOND_ENDING, START, END],
            (0, 1, 0, 2, 3, 4, 3, 4),
        ),
        (
            [PLAIN, RepeatMarks(ending_numbers=(1, 2), ends_repeat=True), PLAIN],
            (0, 1, 0, 1, 0, 2),
        ),
        (
            [
                PLAIN,
                FIRST_ENDING,
                RepeatMarks(ending_numbers=(2,), ends_repeat=True),
                RepeatMarks(ending_numbers=(3,)),
                PLAIN,
            ],
            (0, 1, 0, 2, 0, 3, 4),
        ),
    ],
)
def test_measures_are_played_with_repeats_and_endings(
    marks: list[RepeatMarks], expected_order: tuple[int, ...]
) -> None:
    assert playback_order(marks) == expected_order


@pytest.mark.parametrize("ending_numbers", [(0,), (1, 1), (12,)])
def test_ending_numbers_are_counted_from_one_and_listed_once(
    ending_numbers: tuple[int, ...],
) -> None:
    with pytest.raises(InvalidDomainValueError):
        RepeatMarks(ending_numbers=ending_numbers)

"""Repeat bar lines and endings of a measure."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import chain

from app.domain.shared.validation import require_int_in_range, require_unique

FIRST_ENDING_NUMBER = 1
ALLOWED_ENDING_NUMBERS = range(FIRST_ENDING_NUMBER, 9)
"""Each ending repeats the section once more, so a misread large number must not get through."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RepeatMarks:
    """What a measure says about repeating.

    Attributes:
        starts_repeat: A repeat sign stands at the left bar line.
        ends_repeat: A repeat sign stands at the right bar line.
        ending_numbers: The numbers of the ending bracket over the measure, e.g. (1,) for a
            first ending or (2, 3) for one played the second and third time. Empty outside
            endings.
    """

    starts_repeat: bool = False
    ends_repeat: bool = False
    ending_numbers: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        """Check that ending numbers are counted from 1 and listed once."""
        require_unique(field_name="ending numbers", values=self.ending_numbers)
        for ending_number in self.ending_numbers:
            require_int_in_range(
                field_name="ending number",
                value=ending_number,
                allowed_values=ALLOWED_ENDING_NUMBERS,
            )


NO_REPEAT_MARKS = RepeatMarks()


def combined_repeat_marks(repeat_marks: Sequence[RepeatMarks]) -> RepeatMarks:
    """What several staves or parts say about one measure: a sign any of them has counts."""
    ending_numbers = set(chain.from_iterable(marks.ending_numbers for marks in repeat_marks))
    return RepeatMarks(
        starts_repeat=any(marks.starts_repeat for marks in repeat_marks),
        ends_repeat=any(marks.ends_repeat for marks in repeat_marks),
        ending_numbers=tuple(sorted(ending_numbers)),
    )

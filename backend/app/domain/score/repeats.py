"""Repeat bar lines and endings of a measure."""

from dataclasses import dataclass

from app.domain.validation import require_at_least, require_unique

FIRST_ENDING_NUMBER = 1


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
            require_at_least(
                field_name="ending number", value=ending_number, minimum=FIRST_ENDING_NUMBER
            )


NO_REPEAT_MARKS = RepeatMarks()

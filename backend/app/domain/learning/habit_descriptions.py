"""A writer's habit in words."""

from app.domain.learning.misreads import MisreadKind
from app.domain.score.instruments.staff_position import TOP_LINE_POSITION

_ORDINALS = ("first", "second", "third", "fourth", "fifth")


def describe_place(position: int) -> str:
    """Where a staff position is, e.g. `on the second line`."""
    if position == -1:
        return "just below the staff"
    if position == TOP_LINE_POSITION + 1:
        return "just above the staff"
    if position < 0:
        return "on or between short lines below the staff"
    if position > TOP_LINE_POSITION:
        return "on or between short lines above the staff"
    line_or_space, is_space = divmod(position, 2)
    ordinal = _ORDINALS[line_or_space]
    if is_space:
        return f"in the {ordinal} space"
    return f"on the {ordinal} line"


def describe_habit(habit: MisreadKind) -> str:
    """The habit as one sentence."""
    how_far = "one step" if abs(habit.steps) == 1 else "two steps"
    direction = "high" if habit.steps > 0 else "low"
    place = describe_place(habit.written_position)
    return f"Notes {place} have been read {how_far} too {direction}."

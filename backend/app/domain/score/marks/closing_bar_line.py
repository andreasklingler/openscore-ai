"""The kind of bar line that closes a measure, where it is not an ordinary single line."""

from collections.abc import Sequence
from enum import StrEnum


class ClosingBarLine(StrEnum):
    """A bar line that says more than "the measure ends"."""

    DOUBLE = "double"
    """Two thin lines, which end a section."""

    FINAL = "final"
    """A thin and a thick line, which end the piece."""


def combined_closing_bar_line(
    bar_lines: Sequence[ClosingBarLine | None],
) -> ClosingBarLine | None:
    """What several staves say about one measure: a final line wins over a double one."""
    for bar_line in (ClosingBarLine.FINAL, ClosingBarLine.DOUBLE):
        if bar_line in bar_lines:
            return bar_line
    return None

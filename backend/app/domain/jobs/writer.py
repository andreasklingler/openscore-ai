"""Whose handwriting a piece is in."""

from dataclasses import dataclass

WRITER_NAME_MAX_LENGTH = 100


@dataclass(frozen=True, slots=True, kw_only=True)
class JobWriter:
    """The writer of a job's piece and whether the writer's habits are checked.

    Attributes:
        name: Whose handwriting it is, `None` until the user says.
        checks_habits: Whether notes the writer is often misread on are shown.
    """

    name: str | None
    checks_habits: bool

"""What the user chose for the staves of a sheet: split or joint, keyboard parts, skipped.

The sheet survey's confirm step will fill it; without it the reading decides. See part
assignment in docs/spec/modules/layout.md. Pure domain code.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.shared.validation import require_at_least, require_unique


class StaffSharing(StrEnum):
    """What the two singers of a shared staff become."""

    SPLIT = "split"
    JOINT = "joint"


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffChoice:
    """What the user chose for one staff of the sheet's first system.

    Attributes:
        staff_number: The staff in the first system, counted from 1 from the top.
        sharing: What a shared staff becomes; None leaves it to the reading.
        keyboard_group: Staves with the same number form one keyboard part; None for a staff
            that belongs to none.
        is_skipped: Whether the staff is left out of the score.
        is_kept_apart: Whether the user said the staff is not part of an instrument with its
            neighbours, so its brace does not group it.
    """

    staff_number: int
    sharing: StaffSharing | None = None
    keyboard_group: int | None = None
    is_skipped: bool = False
    is_kept_apart: bool = False

    def __post_init__(self) -> None:
        """Check the numbers."""
        require_at_least(field_name="staff_number", value=self.staff_number, minimum=1)
        if self.keyboard_group is not None:
            require_at_least(field_name="keyboard_group", value=self.keyboard_group, minimum=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffLayoutChoice:
    """The user's choice for the staves of the first system; a staff not listed is not chosen.

    Attributes:
        staves: At most one choice per staff.
    """

    staves: tuple[StaffChoice, ...]

    def __post_init__(self) -> None:
        """Check that no staff is chosen twice."""
        require_unique(
            field_name="chosen staff numbers",
            values=[choice.staff_number for choice in self.staves],
        )


NO_STAFF_CHOICE = StaffLayoutChoice(staves=())

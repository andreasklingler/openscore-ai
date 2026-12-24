"""The staves of a part: how many a file needs, and which voices each one holds.

A choir line has one staff, where two singers may share it as two voices. A piano or organ part
has two or three.
"""

from app.domain.score.marks.directions import ClefChange, Direction
from app.domain.score.model.measure import Measure, Voice


def voices_on_staff(*, measure: Measure, staff_number: int) -> tuple[Voice, ...]:
    """Return the voices of a measure that are written on one staff.

    Args:
        measure: The measure to read.
        staff_number: The staff within the part, counted from 1.

    Returns:
        The voices in the measure's order. Empty if nothing was read on the staff.
    """
    return tuple(voice for voice in measure.voices if voice.staff_number == staff_number)


def directions_on_staff(
    *,
    directions: tuple[Direction, ...],
    staff_number: int,
    part_staff_numbers: tuple[int, ...],
) -> tuple[Direction, ...]:
    """Return the directions written on one staff.

    A direction of a staff the part does not have goes to the top staff, so it is not lost.
    A clef change of such a staff is left out, because it would change the top staff's clef.
    """
    top_staff_number = part_staff_numbers[0]
    directions_of_staff: list[Direction] = []
    for direction in directions:
        written_staff_number = direction.place.staff_number
        if written_staff_number not in part_staff_numbers:
            if isinstance(direction, ClefChange):
                continue
            written_staff_number = top_staff_number
        if written_staff_number == staff_number:
            directions_of_staff.append(direction)
    return tuple(directions_of_staff)

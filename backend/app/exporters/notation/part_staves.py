"""The staves of a part: how many a file needs, and which voices each one holds.

A choir line has one staff, where two singers may share it as two voices. A piano or organ part
has two or three.
"""

from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
)
from app.domain.score.marks.directions import (
    ClefChange,
    Direction,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
)


def staff_numbers_of_part(part: Part) -> tuple[int, ...]:
    """Return the numbers of all staves of a part, from the top one down.

    Args:
        part: The part to read.

    Returns:
        1 up to the highest staff number that has a voice or a printed clef in any measure. A
        staff between them with nothing read on it is still part of the instrument.
    """
    highest_staff_number = FIRST_STAFF_NUMBER
    for measure in part.measures:
        voice_staff_numbers = [voice.staff_number for voice in measure.voices]
        clef_staff_numbers = [clef.staff_number for clef in measure.printed_clefs]
        highest_staff_number = max(highest_staff_number, *voice_staff_numbers, *clef_staff_numbers)
    return tuple(range(FIRST_STAFF_NUMBER, highest_staff_number + 1))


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

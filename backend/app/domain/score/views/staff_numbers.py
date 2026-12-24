"""Which staves a part is written on."""

from app.domain.score.basics.signatures import FIRST_STAFF_NUMBER
from app.domain.score.model.score import Part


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

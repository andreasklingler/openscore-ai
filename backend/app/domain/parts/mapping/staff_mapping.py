"""Map the staves of every system to the lines of the score.

A score line is what one staff position stands for on the whole sheet, such as the soprano and
alto staff. A system that leaves out a resting singer shows fewer staves, so the place of a
staff in its system does not name its line. Labels, clefs, braces and the previous system do.
The line order is the score order. See part assignment in docs/spec/modules/layout.md. Pure
domain code without I/O.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import groupby

from app.domain.parts.mapping.system_placement import (
    Line,
    SystemToPlace,
    label_of_staves,
    lines_with_system,
    place_system,
    reading_order,
)
from app.domain.parts.model.part_assignment import StaffPosition
from app.domain.parts.model.part_labels import ComparableLabel
from app.domain.parts.model.staff_readings import StaffReading
from app.domain.shared.validation import require_not_empty, require_unique


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreLine:
    """One line of the score and the staves that show it.

    Attributes:
        staves: The staff of each system that shows the line, in reading order, at least one.
    """

    staves: tuple[StaffReading, ...]

    def __post_init__(self) -> None:
        """Check that the line is shown somewhere."""
        require_not_empty(field_name="staves", values=self.staves)

    @property
    def label(self) -> ComparableLabel | None:
        """The first label in reading order that names singers, or else the first label."""
        return label_of_staves(self.staves)


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffMapping:
    """Which line of the score every staff belongs to.

    Attributes:
        lines: The lines in score order.
        guessed_positions: The staves whose line is a guess: another line, or a line of
            their own, would fit just as well.
    """

    lines: tuple[ScoreLine, ...]
    guessed_positions: frozenset[StaffPosition] = frozenset()

    def __post_init__(self) -> None:
        """Check that every staff is on one line only."""
        positions = [staff.position for line in self.lines for staff in line.staves]
        require_unique(field_name="staff positions", values=positions)


@dataclass(frozen=True, slots=True, kw_only=True)
class _MappedSoFar:
    """The lines after the systems mapped so far.

    Attributes:
        lines: The lines in score order.
        previous_line_keys: The lines the system mapped last shows.
        guessed_positions: The staves whose line is a guess.
    """

    lines: tuple[Line, ...]
    previous_line_keys: frozenset[int] = frozenset()
    guessed_positions: frozenset[StaffPosition] = frozenset()


def staff_mapping_from_readings(readings: Sequence[StaffReading]) -> StaffMapping:
    """Map every staff of the sheet to a line of the score.

    The first system with the most staves sets the lines. Every other system is aligned with
    them in order, so lines it leaves out are skipped. A staff whose label names singers that
    no line in reach has becomes a new line between its neighbours.

    Args:
        readings: One reading per staff of the sheet, in any order.

    Returns:
        The lines in score order and the staves whose line is only a guess.

    Raises:
        InvalidDomainValueError: If a staff is listed twice.
    """
    require_unique(field_name="staff positions", values=[reading.position for reading in readings])
    systems = _systems_of(readings)
    if not systems:
        return StaffMapping(lines=())
    reference_index = max(range(len(systems)), key=lambda index: len(systems[index]))
    mapped = _MappedSoFar(lines=_lines_from_reference(systems[reference_index]))
    for system_index, staves in enumerate(systems):
        # The reference system set the lines, so its staves are on them already.
        if system_index != reference_index:
            mapped = _with_system_placed(mapped=mapped, staves=staves)
        shown_keys = _keys_of_lines_showing(lines=mapped.lines, staves=staves)
        mapped = replace(mapped, previous_line_keys=shown_keys)
    score_lines = tuple(
        ScoreLine(staves=tuple(sorted(line.staves, key=reading_order))) for line in mapped.lines
    )
    return StaffMapping(lines=score_lines, guessed_positions=mapped.guessed_positions)


def _with_system_placed(*, mapped: _MappedSoFar, staves: tuple[StaffReading, ...]) -> _MappedSoFar:
    system = SystemToPlace(
        staves=staves, lines=mapped.lines, previous_line_keys=mapped.previous_line_keys
    )
    placement = place_system(system)
    guessed_in_system = frozenset(
        staves[staff_index].position for staff_index in placement.guessed_staff_indexes
    )
    return replace(
        mapped,
        lines=lines_with_system(system=system, placement=placement),
        guessed_positions=mapped.guessed_positions | guessed_in_system,
    )


def _page_and_system(reading: StaffReading) -> tuple[int, int]:
    return reading.position.page_number, reading.position.system_number


def _systems_of(readings: Sequence[StaffReading]) -> list[tuple[StaffReading, ...]]:
    ordered_readings = sorted(readings, key=reading_order)
    return [tuple(staves) for _, staves in groupby(ordered_readings, key=_page_and_system)]


def _lines_from_reference(staves: tuple[StaffReading, ...]) -> tuple[Line, ...]:
    return tuple(Line(key=key, staves=(staff,)) for key, staff in enumerate(staves))


def _keys_of_lines_showing(
    *, lines: tuple[Line, ...], staves: tuple[StaffReading, ...]
) -> frozenset[int]:
    positions = {staff.position for staff in staves}
    return frozenset(
        line.key for line in lines if any(staff.position in positions for staff in line.staves)
    )

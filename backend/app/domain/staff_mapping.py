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

from app.domain.part_assignment import StaffCountMismatch, StaffPosition
from app.domain.part_labels import singers_in_label
from app.domain.score.signatures import Clef
from app.domain.score.voice_type import VoiceType
from app.domain.staff_readings import StaffReading
from app.domain.validation import require_not_empty, require_unique

_PLACED_SCORE = 1000
"""Outweighs everything else, so as many staves as possible get an existing line."""
_SAME_LABEL_SCORE = 100
_SHARED_SINGER_SCORE = 50
_CLEF_SCORE = 10
_BRACE_SCORE = 2
_SHOWN_IN_PREVIOUS_SYSTEM_SCORE = 1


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


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffMapping:
    """Which line of the score every staff belongs to.

    Attributes:
        lines: The lines in score order.
        guessed_positions: The staves that could belong to another line just as well.
        staff_count_mismatches: One per page with a guessed staff, in page order.
    """

    lines: tuple[ScoreLine, ...]
    guessed_positions: frozenset[StaffPosition] = frozenset()
    staff_count_mismatches: tuple[StaffCountMismatch, ...] = ()

    def __post_init__(self) -> None:
        """Check that every staff is on one line only."""
        positions = [staff.position for line in self.lines for staff in line.staves]
        require_unique(field_name="staff positions", values=positions)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Label:
    """A printed label made comparable.

    Attributes:
        singers: The voice and number of each singer named; empty for any other text.
        text: The label in lower case without dots and spaces.
    """

    singers: frozenset[tuple[VoiceType, int | None]]
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _Line:
    """A score line while the systems are mapped.

    Attributes:
        key: Names the line while others are inserted before it.
        staves: The staves mapped to it so far.
        label: The first label printed on one of them.
        clef: The clef printed last on one of them.
        is_braced: Whether one of them is in a brace group.
    """

    key: int
    staves: tuple[StaffReading, ...] = ()
    label: _Label | None = None
    clef: Clef | None = None
    is_braced: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class _SystemToPlace:
    """The staves of one system and the lines they are placed on."""

    staves: tuple[StaffReading, ...]
    lines: tuple[_Line, ...]
    previous_line_keys: frozenset[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Placement:
    """Where one system's staves go.

    Attributes:
        line_indexes: Per staff the index of its line, or None for a new line.
        guessed_staff_indexes: The staves that another line would fit just as well.
    """

    line_indexes: tuple[int | None, ...]
    guessed_staff_indexes: frozenset[int]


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
    lines = _lines_from_reference(systems[reference_index])
    guessed_positions: set[StaffPosition] = set()
    previous_line_keys: frozenset[int] = frozenset()
    for system_index, staves in enumerate(systems):
        if system_index == reference_index:
            previous_line_keys = _keys_of_lines_showing(lines=lines, staves=staves)
            continue
        system = _SystemToPlace(staves=staves, lines=lines, previous_line_keys=previous_line_keys)
        placement = _place_system(system)
        lines = _lines_with_system(system=system, placement=placement)
        previous_line_keys = _keys_of_lines_showing(lines=lines, staves=staves)
        guessed_positions.update(
            staves[staff_index].position for staff_index in placement.guessed_staff_indexes
        )
    return StaffMapping(
        lines=tuple(
            ScoreLine(staves=tuple(sorted(line.staves, key=_reading_order))) for line in lines
        ),
        guessed_positions=frozenset(guessed_positions),
        staff_count_mismatches=_staff_count_mismatches(
            systems=systems, line_count=len(lines), guessed_positions=guessed_positions
        ),
    )


def _reading_order(reading: StaffReading) -> tuple[int, int, int]:
    position = reading.position
    return position.page_number, position.system_number, position.staff_number


def _page_and_system(reading: StaffReading) -> tuple[int, int]:
    return reading.position.page_number, reading.position.system_number


def _systems_of(readings: Sequence[StaffReading]) -> list[tuple[StaffReading, ...]]:
    ordered_readings = sorted(readings, key=_reading_order)
    return [tuple(staves) for _, staves in groupby(ordered_readings, key=_page_and_system)]


def _lines_from_reference(staves: tuple[StaffReading, ...]) -> tuple[_Line, ...]:
    return tuple(
        _line_with_staff(line=_Line(key=key), staff=staff) for key, staff in enumerate(staves)
    )


def _line_with_staff(*, line: _Line, staff: StaffReading) -> _Line:
    return replace(
        line,
        staves=(*line.staves, staff),
        label=line.label or _label_of(staff),
        clef=staff.clef or line.clef,
        is_braced=line.is_braced or staff.brace_group is not None,
    )


def _label_of(staff: StaffReading) -> _Label | None:
    if staff.part_label is None:
        return None
    singers = frozenset(
        (singer.voice_type, singer.number) for singer in singers_in_label(staff.part_label)
    )
    text = "".join(staff.part_label.lower().replace(".", " ").split())
    return _Label(singers=singers, text=text)


def _keys_of_lines_showing(
    *, lines: tuple[_Line, ...], staves: tuple[StaffReading, ...]
) -> frozenset[int]:
    positions = {staff.position for staff in staves}
    return frozenset(
        line.key for line in lines if any(staff.position in positions for staff in line.staves)
    )


def _match_score(*, system: _SystemToPlace, staff_index: int, line_index: int) -> int | None:
    """Rate how well a staff fits a line; None when their labels name different singers."""
    staff = system.staves[staff_index]
    line = system.lines[line_index]
    label_score = _label_score(staff_label=_label_of(staff), line_label=line.label)
    if label_score is None:
        return None
    score = _PLACED_SCORE + label_score
    if staff.clef is not None and line.clef is not None:
        score += _CLEF_SCORE if staff.clef is line.clef else -_CLEF_SCORE
    if (staff.brace_group is not None) == line.is_braced:
        score += _BRACE_SCORE
    if line.key in system.previous_line_keys:
        score += _SHOWN_IN_PREVIOUS_SYSTEM_SCORE
    return score


def _label_score(*, staff_label: _Label | None, line_label: _Label | None) -> int | None:
    """Rate two labels. Only recognised singers can rule a line out: the AI may misread text."""
    if staff_label is None or line_label is None:
        return 0
    if staff_label.text == line_label.text:
        return _SAME_LABEL_SCORE
    if not staff_label.singers or not line_label.singers:
        return 0
    if staff_label.singers == line_label.singers:
        return _SAME_LABEL_SCORE
    if staff_label.singers & line_label.singers:
        return _SHARED_SINGER_SCORE
    return None


def _best_scores_of_prefixes(system: _SystemToPlace) -> list[list[int]]:
    """`scores[s][l]`: the best score for the first s staves and the first l lines."""
    scores = [[0] * (len(system.lines) + 1) for _ in range(len(system.staves) + 1)]
    for staff_count in range(1, len(system.staves) + 1):
        for line_count in range(1, len(system.lines) + 1):
            best = max(scores[staff_count - 1][line_count], scores[staff_count][line_count - 1])
            match_score = _match_score(
                system=system, staff_index=staff_count - 1, line_index=line_count - 1
            )
            if match_score is not None:
                best = max(best, scores[staff_count - 1][line_count - 1] + match_score)
            scores[staff_count][line_count] = best
    return scores


def _best_scores_of_suffixes(system: _SystemToPlace) -> list[list[int]]:
    """`scores[s][l]`: the best score for the staves from s on and the lines from l on."""
    scores = [[0] * (len(system.lines) + 1) for _ in range(len(system.staves) + 1)]
    for staff_index in reversed(range(len(system.staves))):
        for line_index in reversed(range(len(system.lines))):
            best = max(scores[staff_index + 1][line_index], scores[staff_index][line_index + 1])
            match_score = _match_score(
                system=system, staff_index=staff_index, line_index=line_index
            )
            if match_score is not None:
                best = max(best, scores[staff_index + 1][line_index + 1] + match_score)
            scores[staff_index][line_index] = best
    return scores


def _place_system(system: _SystemToPlace) -> _Placement:
    """Align a system's staves with the lines, keeping both in order."""
    prefix_scores = _best_scores_of_prefixes(system)
    suffix_scores = _best_scores_of_suffixes(system)
    best_score = suffix_scores[0][0]
    fitting_lines: list[list[int]] = []
    for staff_index in range(len(system.staves)):
        line_indexes: list[int] = []
        for line_index in range(len(system.lines)):
            match_score = _match_score(
                system=system, staff_index=staff_index, line_index=line_index
            )
            if match_score is None:
                continue
            score_through_match = (
                prefix_scores[staff_index][line_index]
                + match_score
                + suffix_scores[staff_index + 1][line_index + 1]
            )
            if score_through_match == best_score:
                line_indexes.append(line_index)
        fitting_lines.append(line_indexes)
    return _Placement(
        line_indexes=_topmost_alignment(system=system, suffix_scores=suffix_scores),
        guessed_staff_indexes=frozenset(
            staff_index
            for staff_index, line_indexes in enumerate(fitting_lines)
            if len(line_indexes) > 1
        ),
    )


def _topmost_alignment(
    *, system: _SystemToPlace, suffix_scores: Sequence[Sequence[int]]
) -> tuple[int | None, ...]:
    """Walk one best alignment, giving each staff the topmost line that still reaches it."""
    line_indexes: list[int | None] = []
    line_index = 0
    for staff_index in range(len(system.staves)):
        best_score = suffix_scores[staff_index][line_index]
        chosen_index: int | None = None
        for candidate_index in range(line_index, len(system.lines)):
            match_score = _match_score(
                system=system, staff_index=staff_index, line_index=candidate_index
            )
            if match_score is None:
                continue
            if match_score + suffix_scores[staff_index + 1][candidate_index + 1] == best_score:
                chosen_index = candidate_index
                break
        line_indexes.append(chosen_index)
        if chosen_index is not None:
            line_index = chosen_index + 1
    return tuple(line_indexes)


def _lines_with_system(*, system: _SystemToPlace, placement: _Placement) -> tuple[_Line, ...]:
    """Add the placed staves to their lines and insert new lines after the staff above."""
    lines = list(system.lines)
    next_key = max(line.key for line in lines) + 1
    insert_index = 0
    inserted_count = 0
    for staff, line_index in zip(system.staves, placement.line_indexes, strict=True):
        if line_index is None:
            new_line = _line_with_staff(line=_Line(key=next_key), staff=staff)
            lines.insert(insert_index, new_line)
            next_key += 1
            inserted_count += 1
            insert_index += 1
        else:
            shifted_index = line_index + inserted_count
            lines[shifted_index] = _line_with_staff(line=lines[shifted_index], staff=staff)
            insert_index = shifted_index + 1
    return tuple(lines)


def _staff_count_mismatches(
    *,
    systems: Sequence[tuple[StaffReading, ...]],
    line_count: int,
    guessed_positions: set[StaffPosition],
) -> tuple[StaffCountMismatch, ...]:
    """Report every page with a staff whose line is a guess."""
    guessed_pages = sorted({position.page_number for position in guessed_positions})
    mismatches: list[StaffCountMismatch] = []
    for page_number in guessed_pages:
        staff_counts = tuple(
            len(staves) for staves in systems if staves[0].position.page_number == page_number
        )
        if any(staff_count != line_count for staff_count in staff_counts):
            mismatch = StaffCountMismatch(
                page_number=page_number,
                expected_staff_count=line_count,
                staff_counts=staff_counts,
            )
            mismatches.append(mismatch)
    return tuple(mismatches)

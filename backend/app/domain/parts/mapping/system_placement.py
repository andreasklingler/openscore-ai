"""Find which lines of the score the staves of one system continue, by their scores."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.domain.parts.model.part_labels import (
    ComparableLabel,
    LabelMatch,
    comparable_label,
    label_match,
)
from app.domain.parts.model.staff_readings import StaffReading
from app.domain.score.basics.signatures import Clef
from app.domain.score.instruments.voice_type import VoiceType

_PLACED_SCORE = 1000
"""Outweighs everything else, so as many staves as possible get an existing line."""

_SAME_LABEL_SCORE = 100

_SHARED_SINGER_SCORE = 50

_CLEF_SCORE = 10

_BRACE_SCORE = 2

_SHOWN_IN_PREVIOUS_SYSTEM_SCORE = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Line:
    """A score line while the systems are mapped.

    Attributes:
        key: Names the line while others are inserted before it.
        staves: The staves mapped to it so far, in any order.
    """

    key: int
    staves: tuple[StaffReading, ...]

    @property
    def label(self) -> ComparableLabel | None:
        """The first label in reading order that names singers, or else the first label."""
        return label_of_staves(self.staves)

    @property
    def is_braced(self) -> bool:
        """Whether one of the staves is in a brace group."""
        return any(staff.brace_group is not None for staff in self.staves)

    def clef_near(self, staff: StaffReading) -> Clef | None:
        """The clef printed last before a staff, or else the first one printed after it."""
        clef_staves = sorted(
            (line_staff for line_staff in self.staves if line_staff.clef is not None),
            key=reading_order,
        )
        if not clef_staves:
            return None
        earlier_staves = [
            line_staff
            for line_staff in clef_staves
            if reading_order(line_staff) < reading_order(staff)
        ]
        nearest_staff = earlier_staves[-1] if earlier_staves else clef_staves[0]
        return nearest_staff.clef


@dataclass(frozen=True, slots=True, kw_only=True)
class SystemToPlace:
    """The staves of one system and the lines they are placed on."""

    staves: tuple[StaffReading, ...]
    lines: tuple[Line, ...]
    previous_line_keys: frozenset[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Placement:
    """Where one system's staves go.

    Attributes:
        line_indexes: Per staff the index of its line, or None for a new line.
        guessed_staff_indexes: The staves whose place is a guess.
    """

    line_indexes: tuple[int | None, ...]
    guessed_staff_indexes: frozenset[int]


def reading_order(reading: StaffReading) -> tuple[int, int, int]:
    """Order staff readings by page, system and staff."""
    position = reading.position
    return position.page_number, position.system_number, position.staff_number


def label_of_staves(staves: tuple[StaffReading, ...]) -> ComparableLabel | None:
    """Return the label that names a line, from its staves in reading order."""
    labels = [
        label
        for staff in sorted(staves, key=reading_order)
        if (label := _label_of(staff)) is not None
    ]
    labels_with_singers = [label for label in labels if label.singers]
    return next(iter(labels_with_singers or labels), None)


def _label_of(staff: StaffReading) -> ComparableLabel | None:
    if staff.part_label is None:
        return None
    return comparable_label(staff.part_label)


def _match_score(*, system: SystemToPlace, staff_index: int, line_index: int) -> int | None:
    """Rate how well a staff fits a line; None when their labels name different singers."""
    staff = system.staves[staff_index]
    line = system.lines[line_index]
    label_score = _label_score(staff_label=_label_of(staff), line_label=line.label)
    if label_score is None:
        return None
    score = _PLACED_SCORE + label_score
    line_clef = line.clef_near(staff)
    if staff.clef is not None and line_clef is not None:
        score += _CLEF_SCORE if staff.clef is line_clef else -_CLEF_SCORE
    if (staff.brace_group is not None) == line.is_braced:
        score += _BRACE_SCORE
    if line.key in system.previous_line_keys:
        score += _SHOWN_IN_PREVIOUS_SYSTEM_SCORE
    return score


def _label_score(
    *, staff_label: ComparableLabel | None, line_label: ComparableLabel | None
) -> int | None:
    """Rate two labels; None when they name different singers."""
    if staff_label is None or line_label is None:
        return 0
    match label_match(label=staff_label, other_label=line_label):
        case LabelMatch.SAME:
            return _SAME_LABEL_SCORE
        case LabelMatch.SHARED_SINGER:
            return _SHARED_SINGER_SCORE
        case LabelMatch.UNDECIDED:
            return 0
        case LabelMatch.DIFFERENT_SINGERS:
            return None


def _best_scores_of_prefixes(system: SystemToPlace) -> list[list[int]]:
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


def _best_scores_of_suffixes(system: SystemToPlace) -> list[list[int]]:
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


def place_system(system: SystemToPlace) -> _Placement:
    """Align a system's staves with the lines, keeping both in order."""
    prefix_scores = _best_scores_of_prefixes(system)
    suffix_scores = _best_scores_of_suffixes(system)
    best_score = suffix_scores[0][0]
    guessed_staff_indexes: set[int] = set()
    line_indexes = _topmost_alignment(system=system, suffix_scores=suffix_scores)
    for staff_index, line_index in enumerate(line_indexes):
        fitting_line_count = 0
        for candidate_index in range(len(system.lines)):
            match_score = _match_score(
                system=system, staff_index=staff_index, line_index=candidate_index
            )
            if match_score is None:
                continue
            score_through_match = (
                prefix_scores[staff_index][candidate_index]
                + match_score
                + suffix_scores[staff_index + 1][candidate_index + 1]
            )
            fitting_line_count += score_through_match == best_score
        can_be_left_out = any(
            prefix_score + suffix_score == best_score
            for prefix_score, suffix_score in zip(
                prefix_scores[staff_index], suffix_scores[staff_index + 1], strict=True
            )
        )
        place_count = fitting_line_count + can_be_left_out
        opens_a_second_line = line_index is None and _has_line_for_singers_of(
            system=system, staff=system.staves[staff_index]
        )
        if place_count > 1 or opens_a_second_line:
            guessed_staff_indexes.add(staff_index)
    return _Placement(
        line_indexes=line_indexes, guessed_staff_indexes=frozenset(guessed_staff_indexes)
    )


def _has_line_for_singers_of(*, system: SystemToPlace, staff: StaffReading) -> bool:
    """Whether some line already has a singer the staff's label names."""
    staff_label = _label_of(staff)
    if staff_label is None:
        return False
    return any(
        staff_label.shares_a_singer_with(line_label)
        for line in system.lines
        if (line_label := line.label) is not None
    )


def _topmost_alignment(
    *, system: SystemToPlace, suffix_scores: Sequence[Sequence[int]]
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


def _voice_rank(label: ComparableLabel | None) -> int | None:
    """The place of a label's highest voice in the order soprano, alto, tenor, bass."""
    if label is None or not label.singers:
        return None
    voice_order = list(VoiceType)
    return min(voice_order.index(singer.voice_type) for singer in label.singers)


def _index_by_voice_order(*, lines: tuple[Line, ...], staff: StaffReading) -> int:
    """Where a new line goes when its system shows none of the lines.

    Before the first line of a lower voice, or else at the bottom. Such a staff always names
    singers: only two labels naming different singers rule every line out.
    """
    staff_rank = _voice_rank(_label_of(staff))
    if staff_rank is None:
        return len(lines)
    for line_index, line in enumerate(lines):
        line_rank = _voice_rank(line.label)
        if line_rank is not None and line_rank > staff_rank:
            return line_index
    return len(lines)


def lines_with_system(*, system: SystemToPlace, placement: _Placement) -> tuple[Line, ...]:
    """Add the placed staves to their lines and give every other staff a new line.

    A new line goes below the line of the staff above it; above all placed staves it goes
    directly before the line of the first of them.
    """
    lines = list(system.lines)
    next_key = max(line.key for line in lines) + 1
    insert_index = next(
        (index for index in placement.line_indexes if index is not None),
        _index_by_voice_order(lines=system.lines, staff=system.staves[0]),
    )
    inserted_count = 0
    for staff, line_index in zip(system.staves, placement.line_indexes, strict=True):
        if line_index is None:
            lines.insert(insert_index, Line(key=next_key, staves=(staff,)))
            next_key += 1
            inserted_count += 1
            insert_index += 1
        else:
            shifted_index = line_index + inserted_count
            line = lines[shifted_index]
            lines[shifted_index] = replace(line, staves=(*line.staves, staff))
            insert_index = shifted_index + 1
    return tuple(lines)

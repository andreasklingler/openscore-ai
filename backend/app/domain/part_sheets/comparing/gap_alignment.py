"""Align two sequences and keep what has no counterpart, e.g. a missed note or bar.

Unlike the evaluation's alignment (app/domain/comparison/sequence_alignment.py) the result
lists every item of both sequences, and how much two items differ is a number from 0 to 1.
"""

from collections.abc import Callable
from dataclasses import dataclass

GAP_COST = 1.0
"""The cost of an item without a counterpart; two such cost more than one pair of unlike items."""


@dataclass(frozen=True, slots=True, kw_only=True)
class GapCosts:
    """What an item of one side without a counterpart costs, by where it stands.

    Attributes:
        leading: Before the other side's first item.
        trailing: After the other side's last item.
    """

    leading: float = GAP_COST
    trailing: float = GAP_COST


@dataclass(frozen=True, slots=True, kw_only=True)
class AlignmentProblem[T]:
    """The two sequences to align and how unlike two of their items are (0 to 1).

    The gap costs of one side are lowered where that side may run past the other, so its
    surplus stays at that end instead of being scattered between items that belong together.
    """

    first: tuple[T, ...]
    second: tuple[T, ...]
    difference: Callable[[T, T], float]
    first_gaps: GapCosts = GapCosts()
    second_gaps: GapCosts = GapCosts()


@dataclass(frozen=True, slots=True, kw_only=True)
class AlignmentStep:
    """Which items stand opposite each other, by index; None where one side has none."""

    first_index: int | None
    second_index: int | None


def align_with_gaps[T](problem: AlignmentProblem[T]) -> tuple[AlignmentStep, ...]:
    """The cheapest alignment, in sequence order; ties prefer pairing two items."""
    costs = _cost_table(problem)
    steps_from_the_end: list[AlignmentStep] = []
    row, column = len(problem.first), len(problem.second)
    while row > 0 or column > 0:
        step = _last_step(problem=problem, costs=costs, end=_TableCell(row=row, column=column))
        if step.first_index is not None:
            row -= 1
        if step.second_index is not None:
            column -= 1
        steps_from_the_end.append(step)
    return tuple(reversed(steps_from_the_end))


@dataclass(frozen=True, slots=True, kw_only=True)
class _TableCell:
    """How many items of each side are aligned."""

    row: int
    column: int


def _last_step[T](
    *, problem: AlignmentProblem[T], costs: list[list[float]], end: _TableCell
) -> AlignmentStep:
    """The step by which the cheapest alignment reached this cell."""
    row, column = end.row, end.column
    cost = costs[row][column]
    can_pair = row > 0 and column > 0
    if can_pair and cost == costs[row - 1][column - 1] + problem.difference(
        problem.first[row - 1], problem.second[column - 1]
    ):
        return AlignmentStep(first_index=row - 1, second_index=column - 1)
    gap_cost = _cost_of_gap(gaps=problem.first_gaps, position=column, length=len(problem.second))
    if row > 0 and cost == costs[row - 1][column] + gap_cost:
        return AlignmentStep(first_index=row - 1, second_index=None)
    return AlignmentStep(first_index=None, second_index=column - 1)


def _cost_table[T](problem: AlignmentProblem[T]) -> list[list[float]]:
    """`costs[i][j]`: the cost of aligning the first i and the first j items."""
    costs = [[0.0] * (len(problem.second) + 1) for _ in range(len(problem.first) + 1)]
    for row in range(1, len(problem.first) + 1):
        costs[row][0] = costs[row - 1][0] + _cost_of_gap(
            gaps=problem.first_gaps, position=0, length=len(problem.second)
        )
    for column in range(1, len(problem.second) + 1):
        costs[0][column] = costs[0][column - 1] + _cost_of_gap(
            gaps=problem.second_gaps, position=0, length=len(problem.first)
        )
    for row, first_item in enumerate(problem.first, start=1):
        for column, second_item in enumerate(problem.second, start=1):
            costs[row][column] = min(
                costs[row - 1][column - 1] + problem.difference(first_item, second_item),
                costs[row - 1][column]
                + _cost_of_gap(
                    gaps=problem.first_gaps, position=column, length=len(problem.second)
                ),
                costs[row][column - 1]
                + _cost_of_gap(gaps=problem.second_gaps, position=row, length=len(problem.first)),
            )
    return costs


def _cost_of_gap(*, gaps: GapCosts, position: int, length: int) -> float:
    """What a gap costs after `position` of the other side's `length` items."""
    if position == 0:
        return gaps.leading
    if position == length:
        return gaps.trailing
    return GAP_COST

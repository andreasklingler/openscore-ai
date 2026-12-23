"""Align two sequences and keep what has no counterpart, e.g. a missed note or bar.

Unlike the evaluation's alignment (app/domain/comparison/sequence_alignment.py) the result
lists every item of both sequences, and how much two items differ is a number from 0 to 1.
"""

from collections.abc import Callable
from dataclasses import dataclass

GAP_COST = 1.0
"""The cost of an item without a counterpart; two such cost more than one pair of unlike items."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AlignmentProblem[T]:
    """The two sequences to align and how unlike two of their items are (0 to 1)."""

    first: tuple[T, ...]
    second: tuple[T, ...]
    difference: Callable[[T, T], float]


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
        can_pair = row > 0 and column > 0
        if can_pair and costs[row][column] == costs[row - 1][column - 1] + problem.difference(
            problem.first[row - 1], problem.second[column - 1]
        ):
            row, column = row - 1, column - 1
            steps_from_the_end.append(AlignmentStep(first_index=row, second_index=column))
        elif row > 0 and costs[row][column] == costs[row - 1][column] + GAP_COST:
            row -= 1
            steps_from_the_end.append(AlignmentStep(first_index=row, second_index=None))
        else:
            column -= 1
            steps_from_the_end.append(AlignmentStep(first_index=None, second_index=column))
    return tuple(reversed(steps_from_the_end))


def _cost_table[T](problem: AlignmentProblem[T]) -> list[list[float]]:
    """`costs[i][j]`: the cost of aligning the first i and the first j items."""
    costs = [[0.0] * (len(problem.second) + 1) for _ in range(len(problem.first) + 1)]
    for row in range(len(problem.first) + 1):
        costs[row][0] = row * GAP_COST
    for column in range(len(problem.second) + 1):
        costs[0][column] = column * GAP_COST
    for row, first_item in enumerate(problem.first, start=1):
        for column, second_item in enumerate(problem.second, start=1):
            costs[row][column] = min(
                costs[row - 1][column - 1] + problem.difference(first_item, second_item),
                costs[row - 1][column] + GAP_COST,
                costs[row][column - 1] + GAP_COST,
            )
    return costs

"""Align two sequences with an edit distance, for comparing a transcription with its answer key.

Insert, delete and substitute all cost 1; two items are equal when `==` says so. The module
knows nothing about music, so the evaluation can align voice lines of events and anything
else it needs (docs/spec/modules/evaluation.md#how-voice-lines-are-compared).
"""

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import assert_never

EDIT_COST = 1
"""Inserting, deleting and substituting an item all cost the same."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SequencePair[T]:
    """The two sequences to align.

    Attributes:
        transcribed: What the AI read.
        answer_key: The correct items.
    """

    transcribed: tuple[T, ...]
    answer_key: tuple[T, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class AlignedPair[T]:
    """A transcribed item aligned with an answer-key item: a match or a substitution."""

    transcribed: T
    answer_key: T


@dataclass(frozen=True, slots=True, kw_only=True)
class SequenceAlignment[T]:
    """The cheapest alignment of a sequence pair.

    Attributes:
        edit_distance: The cost of the alignment.
        aligned_pairs: The matched and substituted pairs, in sequence order.
    """

    edit_distance: int
    aligned_pairs: tuple[AlignedPair[T], ...]


def align_sequences[T](sequence_pair: SequencePair[T]) -> SequenceAlignment[T]:
    """Align a pair with an edit distance.

    Among alignments of equal cost, the walk back through the cost table prefers
    substitution, then deletion, then insertion, taking the steps from the end of both
    sequences, so results are repeatable.
    """
    costs = _edit_distance_table(sequence_pair)
    aligned_pairs = _aligned_pairs_from_cost_table(costs=costs, sequence_pair=sequence_pair)
    return SequenceAlignment(
        edit_distance=_final_cost(costs=costs, sequence_pair=sequence_pair),
        aligned_pairs=aligned_pairs,
    )


def edit_distance_of_sequences[T](sequence_pair: SequencePair[T]) -> int:
    """The edit distance of the pair, without working out which items are aligned."""
    costs = _edit_distance_table(sequence_pair)
    return _final_cost(costs=costs, sequence_pair=sequence_pair)


type _CostTable = list[list[int]]
"""`costs[i][j]`: the edit distance of the first i answer-key and first j transcribed items."""


def _final_cost[T](*, costs: _CostTable, sequence_pair: SequencePair[T]) -> int:
    return costs[len(sequence_pair.answer_key)][len(sequence_pair.transcribed)]


def _edit_distance_table[T](sequence_pair: SequencePair[T]) -> _CostTable:
    """Fill the classic Levenshtein table."""
    answer_key_items = sequence_pair.answer_key
    transcribed_items = sequence_pair.transcribed
    costs: _CostTable = [
        [0] * (len(transcribed_items) + 1) for _ in range(len(answer_key_items) + 1)
    ]
    for answer_key_index in range(len(answer_key_items) + 1):
        costs[answer_key_index][0] = answer_key_index * EDIT_COST
    for transcribed_index in range(len(transcribed_items) + 1):
        costs[0][transcribed_index] = transcribed_index * EDIT_COST
    for answer_key_index, answer_key_item in enumerate(answer_key_items, start=1):
        for transcribed_index, transcribed_item in enumerate(transcribed_items, start=1):
            cost_before_diagonal = costs[answer_key_index - 1][transcribed_index - 1]
            diagonal_cost = cost_before_diagonal + _diagonal_step_cost(
                transcribed_item=transcribed_item, answer_key_item=answer_key_item
            )
            deletion_cost = costs[answer_key_index - 1][transcribed_index] + EDIT_COST
            insertion_cost = costs[answer_key_index][transcribed_index - 1] + EDIT_COST
            costs[answer_key_index][transcribed_index] = min(
                diagonal_cost, deletion_cost, insertion_cost
            )
    return costs


def _diagonal_step_cost[T](*, transcribed_item: T, answer_key_item: T) -> int:
    """0 for a match, the edit cost for a substitution."""
    if transcribed_item == answer_key_item:
        return 0
    return EDIT_COST


class _AlignmentStep(StrEnum):
    """One step back through the cost table."""

    MATCH_OR_SUBSTITUTION = "match_or_substitution"
    DELETION = "deletion"
    INSERTION = "insertion"


@dataclass(frozen=True, slots=True, kw_only=True)
class _TableCell:
    """A cell of the cost table: how many answer-key and transcribed items are covered."""

    answer_key_index: int
    transcribed_index: int

    def is_start(self) -> bool:
        return self.answer_key_index == 0 and self.transcribed_index == 0


def _aligned_pairs_from_cost_table[T](
    *, costs: _CostTable, sequence_pair: SequencePair[T]
) -> tuple[AlignedPair[T], ...]:
    """Walk back from the end of the table to its start and collect the diagonal steps."""
    cell = _TableCell(
        answer_key_index=len(sequence_pair.answer_key),
        transcribed_index=len(sequence_pair.transcribed),
    )
    aligned_pairs_from_the_end: list[AlignedPair[T]] = []
    while not cell.is_start():
        step = _step_back(costs=costs, sequence_pair=sequence_pair, cell=cell)
        match step:
            case _AlignmentStep.MATCH_OR_SUBSTITUTION:
                aligned_pair = AlignedPair(
                    transcribed=sequence_pair.transcribed[cell.transcribed_index - 1],
                    answer_key=sequence_pair.answer_key[cell.answer_key_index - 1],
                )
                aligned_pairs_from_the_end.append(aligned_pair)
                cell = _TableCell(
                    answer_key_index=cell.answer_key_index - 1,
                    transcribed_index=cell.transcribed_index - 1,
                )
            case _AlignmentStep.DELETION:
                cell = replace(cell, answer_key_index=cell.answer_key_index - 1)
            case _AlignmentStep.INSERTION:
                cell = replace(cell, transcribed_index=cell.transcribed_index - 1)
            case _:
                assert_never(step)
    return tuple(reversed(aligned_pairs_from_the_end))


def _step_back[T](
    *, costs: _CostTable, sequence_pair: SequencePair[T], cell: _TableCell
) -> _AlignmentStep:
    """The first step that explains the cell's cost: substitution, then deletion, then insertion."""
    answer_key_index = cell.answer_key_index
    transcribed_index = cell.transcribed_index
    cell_cost = costs[answer_key_index][transcribed_index]
    can_step_diagonally = answer_key_index > 0 and transcribed_index > 0
    if can_step_diagonally:
        diagonal_step_cost = _diagonal_step_cost(
            transcribed_item=sequence_pair.transcribed[transcribed_index - 1],
            answer_key_item=sequence_pair.answer_key[answer_key_index - 1],
        )
        if costs[answer_key_index - 1][transcribed_index - 1] + diagonal_step_cost == cell_cost:
            return _AlignmentStep.MATCH_OR_SUBSTITUTION
    can_delete = answer_key_index > 0
    if can_delete and costs[answer_key_index - 1][transcribed_index] + EDIT_COST == cell_cost:
        return _AlignmentStep.DELETION
    return _AlignmentStep.INSERTION

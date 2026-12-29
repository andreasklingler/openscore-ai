"""A score seen bar by bar: each column holds one bar in every part."""

from collections.abc import Sequence
from dataclasses import replace

from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score, part_with_measures

type BarColumn = tuple[Measure, ...]
"""One bar in every part, in the score's part order."""


def bar_columns(score: Score) -> list[BarColumn]:
    """The bars of the score, one column each."""
    return list(zip(*(part.measures for part in score.parts), strict=True))


def score_with_columns(*, score: Score, columns: Sequence[BarColumn]) -> Score:
    """The score's parts holding these bars, numbered anew in their order.

    A slur or hairpin that lost an end is dropped.
    """
    rows = zip(*columns, strict=True)
    parts = tuple(
        part_with_measures(
            part=part,
            measures=tuple(replace(measure, index=index) for index, measure in enumerate(row)),
        )
        for part, row in zip(score.parts, rows, strict=True)
    )
    return replace(score, parts=parts)

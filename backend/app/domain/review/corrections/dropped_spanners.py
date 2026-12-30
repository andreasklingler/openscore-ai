"""Bring back the slurs and hairpins that went with a removed note."""

from dataclasses import replace

from app.domain.review.model.edits import RemoveEvent
from app.domain.review.model.recorded_decisions import RecordedDecision
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.score import Part, Score


def score_with_dropped_spanners(
    *, score: Score, score_before: Score, correction: RecordedDecision
) -> Score:
    """Return the score with the spanners at the notes whose removal is undone."""
    removed_ids = {
        edit.element_id for edit in correction.accepted_edits if isinstance(edit, RemoveEvent)
    }
    parts = tuple(
        _part_with_dropped_spanners(
            part=part, part_before=part_before, removed_ids=frozenset(removed_ids)
        )
        for part, part_before in zip(score.parts, score_before.parts, strict=True)
    )
    return replace(score, parts=parts)


def _part_with_dropped_spanners(
    *, part: Part, part_before: Part, removed_ids: frozenset[str]
) -> Part:
    dropped: list[Spanner] = []
    for spanner in part_before.spanners:
        is_at_removed_note = not removed_ids.isdisjoint(
            {spanner.start_element_id, spanner.end_element_id}
        )
        if is_at_removed_note and spanner not in part.spanners:
            dropped.append(spanner)
    return replace(part, spanners=(*part.spanners, *dropped))

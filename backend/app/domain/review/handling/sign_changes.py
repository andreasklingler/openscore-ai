"""Apply an edit of a sign that stands beside the notes: a dynamic, slur or hairpin."""

from dataclasses import replace
from itertools import chain

from app.domain.review.handling.score_replacement import StaleEditError, score_with_measure_replaced
from app.domain.review.model.edits.sign_edit_types import (
    MarkBesideNotes,
    SetDynamic,
    SetSpanner,
    SetWords,
)
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score
from app.domain.score.views.direction_places import measure_with_dynamic, measure_with_words
from app.domain.score.views.spanners_at import chord_ids_of, part_with_element, spanner_from


def score_with_sign(*, score: Score, edit: MarkBesideNotes) -> Score:
    """Apply one edit of a sign to a new score.

    Raises:
        StaleEditError: If the bar or note the sign stands at no longer exists.
    """
    if isinstance(edit, SetDynamic | SetWords):
        return _score_with_direction(score=score, edit=edit)
    return _score_with_spanner(score=score, edit=edit)


def _score_with_direction(*, score: Score, edit: SetDynamic | SetWords) -> Score:
    measures = chain.from_iterable(part.measures for part in score.parts)
    old_measure = next((each for each in measures if each.element_id == edit.measure_id), None)
    if old_measure is None:
        message = f"no measure with id {edit.measure_id!r} in the score"
        raise StaleEditError(message)
    new_measure = _measure_with_direction(measure=old_measure, edit=edit)
    return score_with_measure_replaced(score=score, new_measure=new_measure)


def _measure_with_direction(*, measure: Measure, edit: SetDynamic | SetWords) -> Measure:
    if isinstance(edit, SetWords):
        return measure_with_words(measure=measure, place=edit.place, words=edit.words)
    return measure_with_dynamic(measure=measure, place=edit.place, dynamic=edit.dynamic)


def _score_with_spanner(*, score: Score, edit: SetSpanner) -> Score:
    part = part_with_element(score=score, element_id=edit.element_id)
    if part is None:
        message = f"no note or rest with id {edit.element_id!r} in the score"
        raise StaleEditError(message)
    old_spanner = spanner_from(score=score, element_id=edit.element_id, kind=edit.kind)
    new_spanners = tuple(spanner for spanner in part.spanners if spanner != old_spanner)
    if edit.end_element_id is not None:
        if not chord_ids_of(part=part, element_id=edit.end_element_id):
            message = f"no note or rest with id {edit.end_element_id!r} to end the {edit.kind}"
            raise StaleEditError(message)
        added = Spanner(
            kind=edit.kind,
            start_element_id=edit.element_id,
            end_element_id=edit.end_element_id,
        )
        new_spanners = (*new_spanners, added)
    new_part = replace(part, spanners=new_spanners)
    parts = tuple(new_part if each is part else each for each in score.parts)
    return replace(score, parts=parts)

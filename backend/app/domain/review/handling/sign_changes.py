"""Apply an edit of a sign that stands beside the notes, such as a dynamic, repeat sign or slur."""

from dataclasses import replace
from itertools import chain

from app.domain.review.handling.score_replacement import StaleEditError, score_with_measure_replaced
from app.domain.review.model.edits.sign_edit_types import (
    MarkBesideNotes,
    SetDynamic,
    SetKeySignature,
    SetRepeatSigns,
    SetSpanner,
    SetTimeSignature,
    SetWords,
)
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.marks.spanners import Spanner
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part, Score
from app.domain.score.views.direction_places import measure_with_dynamic, measure_with_words
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.playback_order import bar_index_of
from app.domain.score.views.spanners_at import chord_ids_of, part_with_element, spanner_from


def score_with_sign(*, score: Score, edit: MarkBesideNotes) -> Score:
    """Apply one edit of a sign to a new score.

    Raises:
        StaleEditError: If the bar or note the sign stands at no longer exists.
    """
    if isinstance(edit, SetTimeSignature):
        return _score_with_time_signature(score=score, edit=edit)
    if isinstance(edit, SetKeySignature):
        return _score_with_key_signature(score=score, edit=edit)
    if isinstance(edit, SetRepeatSigns):
        return _score_with_repeat_signs(score=score, edit=edit)
    if isinstance(edit, SetDynamic | SetWords):
        return _score_with_direction(score=score, edit=edit)
    return _score_with_spanner(score=score, edit=edit)


def _score_with_repeat_signs(*, score: Score, edit: SetRepeatSigns) -> Score:
    """All parts repeat together, so the same bar of every part gets the signs."""
    index = bar_index_of(score=score, measure_id=edit.measure_id)
    if index is None:
        message = f"no measure with id {edit.measure_id!r} in the score"
        raise StaleEditError(message)
    changed_score = score
    for part in score.parts:
        new_measure = replace(part.measures[index], repeat_marks=edit.repeat_marks)
        changed_score = score_with_measure_replaced(score=changed_score, new_measure=new_measure)
    return changed_score


def _score_with_time_signature(*, score: Score, edit: SetTimeSignature) -> Score:
    """All parts change their time together."""
    index = bar_index_of(score=score, measure_id=edit.measure_id)
    if index is None:
        message = f"no measure with id {edit.measure_id!r} in the score"
        raise StaleEditError(message)
    changed_score = score
    for part in score.parts:
        measure = _measure_in_the_new_time(part=part, index=index, new_time=edit.time_signature)
        changed_score = score_with_measure_replaced(score=changed_score, new_measure=measure)
    return changed_score


def _measure_in_the_new_time(*, part: Part, index: int, new_time: TimeSignature) -> Measure:
    """The bar prints the new time, unless it holds there anyway.

    It then holds up to the next time signature written in the part, which stays.
    """
    time_before = None if index == 0 else effective_signatures(part)[index - 1].time_signature
    printed_time = None if new_time == time_before else new_time
    return replace(part.measures[index], printed_time_signature=printed_time)


def _score_with_key_signature(*, score: Score, edit: SetKeySignature) -> Score:
    """The user's own bar; the other bars the change reaches have edits of their own."""
    measures = chain.from_iterable(part.measures for part in score.parts)
    old_measure = next((each for each in measures if each.element_id == edit.measure_id), None)
    if old_measure is None:
        message = f"no measure with id {edit.measure_id!r} in the score"
        raise StaleEditError(message)
    new_measure = replace(old_measure, printed_key_signature=edit.printed_key_signature)
    return score_with_measure_replaced(score=score, new_measure=new_measure)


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

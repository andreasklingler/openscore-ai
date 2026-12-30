"""Set back the signs beside the notes that the undone correction changed.

Dynamics, words and repeat signs stand in the bar, slurs and hairpins in the part, so no voice
brings them back.
"""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import chain

from app.domain.review.corrections.user.undo_basics import (
    NothingToUndoError,
    ScoresAroundCorrection,
)
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.score_replacement import StaleEditError, score_with_measure_replaced
from app.domain.review.model.edits.sign_edit_types import (
    SetDynamic,
    SetKeySignature,
    SetRepeatSigns,
    SetSpanner,
    SetTimeSignature,
    SetWords,
)
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.signatures import KeySignature, TimeSignature
from app.domain.score.marks.directions import Dynamic
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score
from app.domain.score.views.direction_places import dynamic_at, words_at
from app.domain.score.views.playback_order import repeat_marks_of_parts
from app.domain.score.views.spanners_at import spanner_from


def score_with_dynamics_of(
    *, score: Score, scores: ScoresAroundCorrection, correction: RecordedDecision
) -> Score:
    """Dynamics stand in the bar, not in a voice: each changed one is set back on its own.

    Raises:
        NothingToUndoError: If it changed again since.
    """
    restored_score = score
    dynamic_edits = [edit for edit in correction.accepted_edits if isinstance(edit, SetDynamic)]
    for edit in dynamic_edits:
        if dynamic_at_edit(score=scores.current, edit=edit) != edit.dynamic:
            message = "The dynamic changed again after your last change, so it cannot be undone."
            raise NothingToUndoError(message=message)
        dynamic = dynamic_at_edit(score=scores.before, edit=edit)
        old_edit = replace(edit, dynamic=dynamic)
        restored_score = apply_score_edit(score=restored_score, edit=old_edit)
    return restored_score


def score_with_words_of(
    *, score: Score, scores: ScoresAroundCorrection, correction: RecordedDecision
) -> Score:
    """Words stand in the bar, not in a voice: each changed one is set back on its own.

    Raises:
        NothingToUndoError: If they changed again since.
    """
    restored_score = score
    words_edits = [edit for edit in correction.accepted_edits if isinstance(edit, SetWords)]
    for edit in words_edits:
        if words_at_edit(score=scores.current, edit=edit) != edit.words:
            message = "The words changed again after your last change, so it cannot be undone."
            raise NothingToUndoError(message=message)
        old_edit = replace(edit, words=words_at_edit(score=scores.before, edit=edit))
        restored_score = apply_score_edit(score=restored_score, edit=old_edit)
    return restored_score


def score_with_repeat_signs_of(
    *, score: Score, scores: ScoresAroundCorrection, correction: RecordedDecision
) -> Score:
    """Each part gets back the signs it had; they may have differed between parts.

    Raises:
        NothingToUndoError: If they changed again since.
    """
    restored_score = score
    edits = [edit for edit in correction.accepted_edits if isinstance(edit, SetRepeatSigns)]
    for edit in edits:
        index = measure_of(score=scores.current, measure_id=edit.measure_id).index
        if repeat_marks_of_parts(scores.current.parts)[index] != edit.repeat_marks:
            message = "The repeat signs changed again after your last change."
            raise NothingToUndoError(message=message)
        for measure in _bars_with_their_old_signs(score=score, before=scores.before, index=index):
            restored_score = score_with_measure_replaced(score=restored_score, new_measure=measure)
    return restored_score


def _bars_with_their_old_signs(*, score: Score, before: Score, index: int) -> Iterator[Measure]:
    """The bar at this place in every part, with the signs it had before the correction.

    Bars are found by their id: a scan or a page read again since may have added bars or parts.
    One that was not there before stays as it is.
    """
    measures = chain.from_iterable(part.measures for part in before.parts)
    old_marks = {measure.element_id: measure.repeat_marks for measure in measures}
    for part in score.parts:
        measure = part.measures[index]
        if measure.element_id in old_marks:
            yield replace(measure, repeat_marks=old_marks[measure.element_id])


@dataclass(frozen=True, slots=True, kw_only=True)
class _PrintedSigns:
    """The time and key a bar prints."""

    time_signature: TimeSignature | None
    key_signature: KeySignature | None


def score_with_printed_signs_of(
    *, score: Score, scores: ScoresAroundCorrection, correction: RecordedDecision
) -> Score:
    """Every bar whose printed time or key the correction changed prints what it did before.

    Raises:
        NothingToUndoError: If it changed again since.
    """
    is_a_signature_change = any(
        isinstance(edit, SetTimeSignature | SetKeySignature) for edit in correction.accepted_edits
    )
    if not is_a_signature_change:
        return score
    before = _printed_signs(scores.before)
    after = _printed_signs(scores.after)
    current = _printed_signs(scores.current)
    changed_ids = [bar_id for bar_id, signs in after.items() if before[bar_id] != signs]
    # A later scan may have removed one of them.
    remaining_ids = [bar_id for bar_id in changed_ids if bar_id in current]
    for bar_id in remaining_ids:
        if current[bar_id] != after[bar_id]:
            message = "The time or key signature changed again after your last change."
            raise NothingToUndoError(message=message)
    restored_score = score
    for bar_id in remaining_ids:
        measure = measure_of(score=restored_score, measure_id=bar_id)
        old_measure = replace(
            measure,
            printed_time_signature=before[bar_id].time_signature,
            printed_key_signature=before[bar_id].key_signature,
        )
        restored_score = score_with_measure_replaced(score=restored_score, new_measure=old_measure)
    return restored_score


def _printed_signs(score: Score) -> dict[ElementId, _PrintedSigns]:
    measures = chain.from_iterable(part.measures for part in score.parts)
    return {
        measure.element_id: _PrintedSigns(
            time_signature=measure.printed_time_signature,
            key_signature=measure.printed_key_signature,
        )
        for measure in measures
    }


def score_with_spanners_of(
    *, score: Score, scores: ScoresAroundCorrection, correction: RecordedDecision
) -> Score:
    """Slurs and hairpins stand in the part: each changed one is set back on its own.

    Raises:
        NothingToUndoError: If it changed again since.
    """
    restored_score = score
    spanner_edits = [edit for edit in correction.accepted_edits if isinstance(edit, SetSpanner)]
    for edit in spanner_edits:
        if end_of_spanner(score=scores.current, edit=edit) != edit.end_element_id:
            message = "The slur or hairpin changed again after your last change."
            raise NothingToUndoError(message=message)
        end_id = end_of_spanner(score=scores.before, edit=edit)
        old_edit = replace(edit, end_element_id=end_id)
        try:
            restored_score = apply_score_edit(score=restored_score, edit=old_edit)
        except StaleEditError as error:
            message = "The note the slur or hairpin ended on is gone, so it cannot be undone."
            raise NothingToUndoError(message=message) from error
    return restored_score


def end_of_spanner(*, score: Score, edit: SetSpanner) -> ElementId | None:
    """Where the slur or hairpin of the edit ends now."""
    spanner = spanner_from(score=score, element_id=edit.element_id, kind=edit.kind)
    return None if spanner is None else spanner.end_element_id


def dynamic_at_edit(*, score: Score, edit: SetDynamic) -> Dynamic | None:
    """The dynamic that stands where the edit puts one."""
    measure = measure_of(score=score, measure_id=edit.measure_id)
    return dynamic_at(measure=measure, place=edit.place)


def words_at_edit(*, score: Score, edit: SetWords) -> str:
    """The words that stand where the edit puts them."""
    return words_at(measure=measure_of(score=score, measure_id=edit.measure_id), place=edit.place)


def measure_of(*, score: Score, measure_id: ElementId) -> Measure:
    """The bar of the score with this id.

    Raises:
        NothingToUndoError: If a scan or a page read again has removed it since.
    """
    measures = chain.from_iterable(part.measures for part in score.parts)
    found = next((each for each in measures if each.element_id == measure_id), None)
    if found is None:
        message = "The bar is gone, so this cannot be undone."
        raise NothingToUndoError(message=message)
    return found

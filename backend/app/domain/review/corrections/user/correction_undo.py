"""Take back the user's own last correction of a note.

The bars of the voices it changed become what they were in the version the user corrected, and
its record is removed, so the AI may change them again.
"""

from dataclasses import dataclass, replace
from itertools import chain

from app.domain.review.corrections.user.sign_undo import (
    score_with_dynamics_of,
    score_with_printed_signs_of,
    score_with_repeat_signs_of,
    score_with_spanners_of,
    score_with_words_of,
)
from app.domain.review.corrections.user.undo_basics import (
    NothingToUndoError,
    ScoresAroundCorrection,
)
from app.domain.review.handling.dropped_spanners import (
    UndoneCorrection,
    score_with_dropped_spanners,
)
from app.domain.review.handling.score_replacement import score_with_measure_replaced
from app.domain.review.model.edits.bar_edit_types import InsertBar, RemoveBar
from app.domain.review.model.edits.score_edit import voice_id_of_edit
from app.domain.review.model.records.recorded_decisions import (
    RecordedDecision,
    is_user_correction,
)
from app.domain.score.basics.element_id import (
    VoiceId,
    voice_id_of_bar,
)
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Score, voices_by_id


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneScore:
    """The next score version."""

    score: Score
    voice_ids: frozenset[VoiceId]
    """The voices that are as before the correction again."""


def voices_of(decision: RecordedDecision) -> frozenset[VoiceId]:
    """The bars of a voice the correction changed."""
    voice_ids = map(voice_id_of_edit, decision.accepted_edits)
    return frozenset(voice_id for voice_id in voice_ids if voice_id is not None)


def measures_of(score: Score) -> chain[Measure]:
    """The bars of every part."""
    return chain.from_iterable(part.measures for part in score.parts)


def last_correction(decisions: tuple[RecordedDecision, ...]) -> RecordedDecision:
    """The user's last correction that is not undone yet.

    Raises:
        NothingToUndoError: If there is none.
    """
    for decision in reversed(decisions):
        if is_user_correction(decision):
            return decision
    message = "There is no change of yours to undo."
    raise NothingToUndoError(message=message)


def undo_correction(*, scores: ScoresAroundCorrection, correction: RecordedDecision) -> UndoneScore:
    """An undo applies only if the corrected voices are still as the correction left them.

    Those voices then become what they were before it.

    Raises:
        NothingToUndoError: If one of these voices changed again since, e.g. by a new reading
            of the page: putting back the old one would lose that change.
    """
    if isinstance(correction.accepted_edits[-1], InsertBar | RemoveBar):
        return _undone_bar_change(scores)
    voice_ids = voices_of(correction)
    _require_voices_unchanged_since(scores=scores, voice_ids=voice_ids)
    score = _score_with_voices_of(
        score=scores.current, old_score=scores.before, voice_ids=voice_ids
    )
    undone = UndoneCorrection(
        score_before=scores.before, score_after=scores.after, voice_ids=voice_ids
    )
    score = score_with_dropped_spanners(score=score, undone=undone)
    score = score_with_dynamics_of(score=score, scores=scores, correction=correction)
    score = score_with_words_of(score=score, scores=scores, correction=correction)
    score = score_with_repeat_signs_of(score=score, scores=scores, correction=correction)
    score = score_with_printed_signs_of(score=score, scores=scores, correction=correction)
    score = score_with_spanners_of(score=score, scores=scores, correction=correction)
    return UndoneScore(score=score, voice_ids=voice_ids)


def _undone_bar_change(scores: ScoresAroundCorrection) -> UndoneScore:
    """Adding or removing a bar moves all that follows, so the whole score goes back."""
    if scores.current != scores.after:
        message = "The score changed since you added or removed this bar, so it cannot be undone."
        raise NothingToUndoError(message=message)
    return UndoneScore(score=scores.before, voice_ids=frozenset())


def _require_voices_unchanged_since(
    *, scores: ScoresAroundCorrection, voice_ids: frozenset[VoiceId]
) -> None:
    current_voices = voices_by_id(scores.current)
    voices_after = voices_by_id(scores.after)
    for voice_id in voice_ids:
        if current_voices.get(voice_id) != voices_after[voice_id]:
            message = "The bar changed again after your last change, so it cannot be undone."
            raise NothingToUndoError(message=message)


def _score_with_voices_of(
    *, score: Score, old_score: Score, voice_ids: frozenset[VoiceId]
) -> Score:
    old_voices = voices_by_id(old_score)
    restored_score = score
    for measure in measures_of(score):
        restored = _measure_with_old_voices(
            measure=measure, old_voices=old_voices, voice_ids=voice_ids
        )
        if restored != measure:
            restored_score = score_with_measure_replaced(score=restored_score, new_measure=restored)
    return restored_score


def _measure_with_old_voices(
    *, measure: Measure, old_voices: dict[VoiceId, Voice], voice_ids: frozenset[VoiceId]
) -> Measure:
    voices: list[Voice] = []
    for voice in measure.voices:
        voice_id = voice_id_of_bar(measure_id=measure.element_id, voice_number=voice.voice_number)
        voices.append(old_voices[voice_id] if voice_id in voice_ids else voice)
    return replace(measure, voices=tuple(voices))

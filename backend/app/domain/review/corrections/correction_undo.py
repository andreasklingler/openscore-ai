"""Take back the user's own last correction of a note.

The bars of the voices it changed become what they were in the version the user corrected, and
its record is removed, so the AI may change them again.
"""

from dataclasses import dataclass, replace
from http import HTTPStatus
from itertools import chain

from app.domain.review.handling.score_replacement import score_with_measure_replaced
from app.domain.review.model.edits import ReplaceEvent, voice_id_of_edit
from app.domain.review.model.recorded_decisions import RecordedDecision, is_user_correction
from app.domain.score.basics.element_id import ElementId, VoiceId, voice_id_of_bar
from app.domain.score.basics.provenance import EventReading
from app.domain.score.model.events import Note, Rest, reading_of
from app.domain.score.model.measure import Measure, Voice, notes_and_rests_of_measure
from app.domain.score.model.score import Score
from app.domain.shared.errors import ErrorCode, OpenScoreError


class NothingToUndoError(OpenScoreError):
    """There is no correction of the user that can be taken back."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneScore:
    """The next score version."""

    score: Score
    voice_ids: frozenset[VoiceId]
    """The voices that are as before the correction again."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneNote:
    """The note whose correction was taken back, to redo it from."""

    element_id: ElementId
    undone: EventReading
    """What the user had made it."""
    restored: EventReading
    """What it says now."""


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


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoresAroundCorrection:
    """The saved versions an undo works with."""

    current: Score
    before: Score
    """The version the user corrected."""
    after: Score
    """The version the correction made."""


def undo_correction(*, scores: ScoresAroundCorrection, correction: RecordedDecision) -> UndoneScore:
    """An undo applies only if the corrected voices are still as the correction left them.

    Those voices then become what they were before it.

    Raises:
        NothingToUndoError: If one of these voices changed again since, e.g. by a new reading
            of the page: putting back the old one would lose that change.
    """
    voice_ids = _voices_of(correction)
    _require_voices_unchanged_since(scores=scores, voice_ids=voice_ids)
    score = _score_with_voices_of(
        score=scores.current, old_score=scores.before, voice_ids=voice_ids
    )
    return UndoneScore(score=score, voice_ids=voice_ids)


def _require_voices_unchanged_since(
    *, scores: ScoresAroundCorrection, voice_ids: frozenset[VoiceId]
) -> None:
    current_voices = _voices_by_id(scores.current)
    voices_after = _voices_by_id(scores.after)
    for voice_id in voice_ids:
        if current_voices.get(voice_id) != voices_after[voice_id]:
            message = "The bar changed again after your last change, so it cannot be undone."
            raise NothingToUndoError(message=message)


def _score_with_voices_of(
    *, score: Score, old_score: Score, voice_ids: frozenset[VoiceId]
) -> Score:
    old_voices = _voices_by_id(old_score)
    restored_score = score
    for measure in _measures(score):
        restored = _measure_with_old_voices(
            measure=measure, old_voices=old_voices, voice_ids=voice_ids
        )
        if restored != measure:
            restored_score = score_with_measure_replaced(score=restored_score, new_measure=restored)
    return restored_score


def _voices_of(decision: RecordedDecision) -> frozenset[VoiceId]:
    voice_ids = map(voice_id_of_edit, decision.accepted_edits)
    return frozenset(voice_id for voice_id in voice_ids if voice_id is not None)


def _measures(score: Score) -> chain[Measure]:
    return chain.from_iterable(part.measures for part in score.parts)


def _voices_by_id(score: Score) -> dict[VoiceId, Voice]:
    voices: dict[VoiceId, Voice] = {}
    for measure in _measures(score):
        for voice in measure.voices:
            voice_id = voice_id_of_bar(
                measure_id=measure.element_id, voice_number=voice.voice_number
            )
            voices[voice_id] = voice
    return voices


def _measure_with_old_voices(
    *, measure: Measure, old_voices: dict[VoiceId, Voice], voice_ids: frozenset[VoiceId]
) -> Measure:
    voices: list[Voice] = []
    for voice in measure.voices:
        voice_id = voice_id_of_bar(measure_id=measure.element_id, voice_number=voice.voice_number)
        voices.append(old_voices[voice_id] if voice_id in voice_ids else voice)
    return replace(measure, voices=tuple(voices))


def undone_note(
    *, correction: RecordedDecision, shown_score: Score, saved_score: Score
) -> UndoneNote:
    """What redo needs: the note, what the user had made it, and what it says now.

    Args:
        correction: The record that is undone.
        shown_score: The score on the screen after the undo.
        saved_score: The score version the undo saved.
    """
    # `correct_note` puts the user's edit last, after the carried edits of the AI.
    edit = correction.accepted_edits[-1]
    if not isinstance(edit, ReplaceEvent):
        message = f"the correction {correction.issue_id} does not end with the user's edit"
        raise ValueError(message)
    # With the bar unlocked, a change of the AI may remove the note from the screen. A redo is
    # then refused, because the note no longer says what it expects.
    shown = _element_of(score=shown_score, element_id=edit.element_id)
    restored = shown or _element_of(score=saved_score, element_id=edit.element_id)
    if restored is None:
        message = f"the undone score has no element {edit.element_id}"
        raise ValueError(message)
    return UndoneNote(
        element_id=edit.element_id, undone=edit.replacement, restored=reading_of(restored)
    )


def _element_of(*, score: Score, element_id: ElementId) -> Note | Rest | None:
    for measure in _measures(score):
        for element in notes_and_rests_of_measure(measure):
            if element.element_id == element_id:
                return element
    return None

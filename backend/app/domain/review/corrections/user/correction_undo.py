"""Take back the user's own last correction of a note.

The bars of the voices it changed become what they were in the version the user corrected, and
its record is removed, so the AI may change them again.
"""

from dataclasses import dataclass, replace
from http import HTTPStatus
from itertools import chain

from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.dropped_spanners import (
    UndoneCorrection,
    score_with_dropped_spanners,
)
from app.domain.review.handling.score_replacement import StaleEditError, score_with_measure_replaced
from app.domain.review.model.edits.note_edit_types import (
    AddChordNote,
    InsertEvent,
    RemoveChordNote,
    RemoveEvent,
    ReplaceEvent,
)
from app.domain.review.model.edits.score_edit import voice_id_of_edit
from app.domain.review.model.edits.sign_edit_types import (
    SetArticulations,
    SetDynamic,
    SetLyrics,
    SetSpanner,
)
from app.domain.review.model.records.recorded_decisions import (
    RecordedDecision,
    is_accepted_proposal,
    is_put_back,
    is_sheet_mistake,
    is_user_correction,
)
from app.domain.review.model.records.undone_changes import (
    UndoneArticulations,
    UndoneChange,
    UndoneChordNote,
    UndoneDynamic,
    UndoneInsertion,
    UndoneMark,
    UndoneNote,
    UndonePutBack,
    UndoneRemoval,
    UndoneReplacement,
    UndoneSpanner,
    UndoneSyllable,
)
from app.domain.score.basics.element_id import (
    ElementId,
    VoiceId,
    measure_and_voice_of,
    voice_id_of_bar,
)
from app.domain.score.basics.provenance import EventReading
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import Dynamic
from app.domain.score.marks.lyrics import Lyric, changed_verse, written_syllable
from app.domain.score.model.events import (
    Event,
    Note,
    Rest,
    articulations_of_event,
    notes_and_rests_of_event,
    reading_of,
)
from app.domain.score.model.measure import Measure, Voice, notes_and_rests_of_measure
from app.domain.score.model.score import Score, voices_by_id
from app.domain.score.views.direction_places import dynamic_at
from app.domain.score.views.spanners_at import spanner_from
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
    undone = UndoneCorrection(
        score_before=scores.before, score_after=scores.after, voice_ids=voice_ids
    )
    score = score_with_dropped_spanners(score=score, undone=undone)
    score = _score_with_dynamics_of(score=score, scores=scores, correction=correction)
    score = _score_with_spanners_of(score=score, scores=scores, correction=correction)
    return UndoneScore(score=score, voice_ids=voice_ids)


def _score_with_dynamics_of(
    *, score: Score, scores: ScoresAroundCorrection, correction: RecordedDecision
) -> Score:
    """Dynamics stand in the bar, not in a voice: each changed one is set back on its own.

    Raises:
        NothingToUndoError: If it changed again since.
    """
    restored_score = score
    dynamic_edits = [edit for edit in correction.accepted_edits if isinstance(edit, SetDynamic)]
    for edit in dynamic_edits:
        if _dynamic_at_edit(score=scores.current, edit=edit) != edit.dynamic:
            message = "The dynamic changed again after your last change, so it cannot be undone."
            raise NothingToUndoError(message=message)
        dynamic = _dynamic_at_edit(score=scores.before, edit=edit)
        old_edit = replace(edit, dynamic=dynamic)
        restored_score = apply_score_edit(score=restored_score, edit=old_edit)
    return restored_score


def _score_with_spanners_of(
    *, score: Score, scores: ScoresAroundCorrection, correction: RecordedDecision
) -> Score:
    """Slurs and hairpins stand in the part: each changed one is set back on its own.

    Raises:
        NothingToUndoError: If it changed again since.
    """
    restored_score = score
    spanner_edits = [edit for edit in correction.accepted_edits if isinstance(edit, SetSpanner)]
    for edit in spanner_edits:
        if _end_of_spanner(score=scores.current, edit=edit) != edit.end_element_id:
            message = "The slur or hairpin changed again after your last change."
            raise NothingToUndoError(message=message)
        end_id = _end_of_spanner(score=scores.before, edit=edit)
        old_edit = replace(edit, end_element_id=end_id)
        try:
            restored_score = apply_score_edit(score=restored_score, edit=old_edit)
        except StaleEditError as error:
            message = "The note the slur or hairpin ended on is gone, so it cannot be undone."
            raise NothingToUndoError(message=message) from error
    return restored_score


def _end_of_spanner(*, score: Score, edit: SetSpanner) -> ElementId | None:
    spanner = spanner_from(score=score, element_id=edit.element_id, kind=edit.kind)
    return None if spanner is None else spanner.end_element_id


def _dynamic_at_edit(*, score: Score, edit: SetDynamic) -> Dynamic | None:
    """The dynamic that stands where the edit puts one."""
    measure = next(each for each in _measures(score) if each.element_id == edit.measure_id)
    return dynamic_at(measure=measure, place=edit.place)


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


def _measure_with_old_voices(
    *, measure: Measure, old_voices: dict[VoiceId, Voice], voice_ids: frozenset[VoiceId]
) -> Measure:
    voices: list[Voice] = []
    for voice in measure.voices:
        voice_id = voice_id_of_bar(measure_id=measure.element_id, voice_number=voice.voice_number)
        voices.append(old_voices[voice_id] if voice_id in voice_ids else voice)
    return replace(measure, voices=tuple(voices))


def undone_change(
    *, correction: RecordedDecision, shown_score: Score, saved_score: Score
) -> UndoneChange:
    """A whole changed bar is only named; of a note change, what redo needs is told."""
    if is_put_back(correction):
        return UndonePutBack(element_id=correction.accepted_edits[-1].element_id)
    if is_accepted_proposal(correction):
        # A proposal is about one voice of one bar.
        (voice_id,) = _voices_of(correction)
        return UndonePutBack(element_id=measure_and_voice_of(voice_id)[0])
    return undone_note(correction=correction, shown_score=shown_score, saved_score=saved_score)


def undone_note(
    *, correction: RecordedDecision, shown_score: Score, saved_score: Score
) -> UndoneNote:
    """What redo needs: what the user had done, and what the note says now.

    Args:
        correction: The record that is undone.
        shown_score: The score on the screen after the undo.
        saved_score: The score version the undo saved.
    """
    scores = _UndoneScores(shown=shown_score, saved=saved_score)
    # `correct_note` puts the user's edit last, after the carried edits of the AI.
    edit = correction.accepted_edits[-1]
    if is_sheet_mistake(correction):
        return UndoneMark(
            element_id=edit.element_id, restored=scores.shown_reading_of(edit.element_id)
        )
    match edit:
        case SetLyrics() | SetArticulations():
            return _undone_annotation(edit=edit, scores=scores)
        case SetDynamic() | SetSpanner():
            return _undone_sign(edit=edit, scores=scores)
        case ReplaceEvent():
            return UndoneReplacement(
                element_id=edit.element_id,
                undone=edit.replacement,
                restored=scores.shown_reading_of(edit.element_id),
            )
        case RemoveEvent() | RemoveChordNote():
            return UndoneRemoval(
                element_id=edit.element_id, restored=scores.shown_reading_of(edit.element_id)
            )
        case AddChordNote():
            return UndoneChordNote(
                element_id=edit.element_id,
                restored=scores.shown_reading_of(edit.element_id),
                pitch=edit.pitch,
            )
        case InsertEvent(previous_element_id=previous_id) if previous_id is not None:
            return UndoneInsertion(
                element_id=previous_id,
                restored=scores.shown_reading_of(previous_id),
                content=edit.content,
            )
        case _:
            message = f"{correction.issue_id} does not end with an edit of the user"
            raise ValueError(message)


def _undone_sign(
    *, edit: SetDynamic | SetSpanner, scores: "_UndoneScores"
) -> UndoneDynamic | UndoneSpanner:
    restored = scores.shown_reading_of(edit.element_id)
    if isinstance(edit, SetSpanner):
        return UndoneSpanner(
            element_id=edit.element_id,
            restored=restored,
            kind=edit.kind,
            undone_end_element_id=edit.end_element_id,
            restored_end_element_id=_end_of_spanner(score=scores.shown, edit=edit),
        )
    return UndoneDynamic(
        element_id=edit.element_id,
        restored=restored,
        undone_dynamic=edit.dynamic,
        restored_dynamic=_dynamic_at_edit(score=scores.shown, edit=edit),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _UndoneScores:
    shown: Score
    saved: Score

    def shown_lyrics_of(self, element_id: ElementId) -> tuple[Lyric, ...]:
        """The words under the note on the screen."""
        element = _element_of(score=self.shown, element_id=element_id)
        element = element or _element_of(score=self.saved, element_id=element_id)
        return element.lyrics if isinstance(element, Note) else ()

    def shown_articulations_of(self, element_id: ElementId) -> tuple[Articulation, ...]:
        """The marks of its chord on the screen."""
        event = _event_of(score=self.shown, element_id=element_id)
        event = event or _event_of(score=self.saved, element_id=element_id)
        return () if event is None else articulations_of_event(event)

    def shown_reading_of(self, element_id: ElementId) -> EventReading:
        """What the note says on the screen.

        With the bar unlocked, a change of the AI may remove the note from the screen; then
        the saved score says it, and a redo is refused because the note is not there.
        """
        element = _element_of(score=self.shown, element_id=element_id)
        element = element or _element_of(score=self.saved, element_id=element_id)
        if element is None:
            message = f"the undone score has no element {element_id}"
            raise ValueError(message)
        return reading_of(element)


def _event_of(*, score: Score, element_id: ElementId) -> Event | None:
    voices = chain.from_iterable(measure.voices for measure in _measures(score))
    for event in chain.from_iterable(voice.events for voice in voices):
        if element_id in (element.element_id for element in notes_and_rests_of_event(event)):
            return event
    return None


def _element_of(*, score: Score, element_id: ElementId) -> Note | Rest | None:
    elements = chain.from_iterable(map(notes_and_rests_of_measure, _measures(score)))
    return next((element for element in elements if element.element_id == element_id), None)


def _undone_annotation(
    *, edit: SetLyrics | SetArticulations, scores: _UndoneScores
) -> UndoneSyllable | UndoneArticulations:
    restored = scores.shown_reading_of(edit.element_id)
    if isinstance(edit, SetArticulations):
        return UndoneArticulations(
            element_id=edit.element_id,
            restored=restored,
            undone_articulations=edit.articulations,
            restored_articulations=scores.shown_articulations_of(edit.element_id),
        )
    shown = scores.shown_lyrics_of(edit.element_id)
    verse = changed_verse(before=shown, after=edit.lyrics)
    return UndoneSyllable(
        element_id=edit.element_id,
        restored=restored,
        verse_number=verse,
        undone_syllable=written_syllable(lyrics=edit.lyrics, verse_number=verse),
        restored_syllable=written_syllable(lyrics=shown, verse_number=verse),
    )

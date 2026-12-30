"""Take back the user's own last correction of a note.

The bars of the voices it changed become what they were in the version the user corrected, and
its record is removed, so the AI may change them again.
"""

from dataclasses import dataclass, replace
from itertools import chain

from app.domain.review.corrections.user.sign_undo import (
    dynamic_at_edit,
    end_of_spanner,
    measure_of,
    score_with_dynamics_of,
    score_with_repeat_signs_of,
    score_with_spanners_of,
    score_with_time_signatures_of,
    score_with_words_of,
    words_at_edit,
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
from app.domain.review.model.edits.note_edit_types import (
    AddChordNote,
    InsertEvent,
    RemoveChordNote,
    RemoveEvent,
    ReplaceEvent,
)
from app.domain.review.model.edits.score_edit import voice_id_of_edit
from app.domain.review.model.edits.sign_edit_types import (
    MarkBesideNotes,
    SetArticulations,
    SetDynamic,
    SetLyrics,
    SetRepeatSigns,
    SetSpanner,
    SetTimeSignature,
    SetWords,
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
    UndoneRepeatSigns,
    UndoneReplacement,
    UndoneSpanner,
    UndoneSyllable,
    UndoneTimeSignature,
    UndoneWords,
)
from app.domain.score.basics.element_id import (
    ElementId,
    VoiceId,
    measure_and_voice_of,
    voice_id_of_bar,
)
from app.domain.score.basics.provenance import EventReading
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.lyrics import Lyric, changed_verse, written_syllable
from app.domain.score.marks.repeats import RepeatMarks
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
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.playback_order import repeat_marks_of_parts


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
    score = score_with_dynamics_of(score=score, scores=scores, correction=correction)
    score = score_with_words_of(score=score, scores=scores, correction=correction)
    score = score_with_repeat_signs_of(score=score, scores=scores, correction=correction)
    score = score_with_time_signatures_of(score=score, scores=scores, correction=correction)
    score = score_with_spanners_of(score=score, scores=scores, correction=correction)
    return UndoneScore(score=score, voice_ids=voice_ids)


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
        case SetDynamic() | SetWords() | SetRepeatSigns() | SetTimeSignature() | SetSpanner():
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
    *, edit: MarkBesideNotes, scores: "_UndoneScores"
) -> UndoneDynamic | UndoneWords | UndoneRepeatSigns | UndoneTimeSignature | UndoneSpanner:
    restored = scores.shown_reading_of(edit.element_id)
    if isinstance(edit, SetSpanner):
        return UndoneSpanner(
            element_id=edit.element_id,
            restored=restored,
            kind=edit.kind,
            undone_end_element_id=edit.end_element_id,
            restored_end_element_id=end_of_spanner(score=scores.shown, edit=edit),
        )
    if isinstance(edit, SetTimeSignature):
        return UndoneTimeSignature(
            element_id=edit.element_id,
            restored=restored,
            undone_time_signature=edit.time_signature,
            restored_time_signature=_shown_time_signature(score=scores.shown, edit=edit),
        )
    if isinstance(edit, SetRepeatSigns):
        return UndoneRepeatSigns(
            element_id=edit.element_id,
            restored=restored,
            undone_repeat_marks=edit.repeat_marks,
            restored_repeat_marks=_shown_repeat_marks(score=scores.shown, edit=edit),
        )
    if isinstance(edit, SetWords):
        return UndoneWords(
            element_id=edit.element_id,
            restored=restored,
            undone_words=edit.words,
            restored_words=words_at_edit(score=scores.shown, edit=edit),
        )
    return UndoneDynamic(
        element_id=edit.element_id,
        restored=restored,
        undone_dynamic=edit.dynamic,
        restored_dynamic=dynamic_at_edit(score=scores.shown, edit=edit),
    )


def _shown_repeat_marks(*, score: Score, edit: SetRepeatSigns) -> RepeatMarks:
    measure = measure_of(score=score, measure_id=edit.measure_id)
    return repeat_marks_of_parts(score.parts)[measure.index]


def _shown_time_signature(*, score: Score, edit: SetTimeSignature) -> TimeSignature | None:
    for part in score.parts:
        times = {
            measure.element_id: signatures.time_signature
            for measure, signatures in zip(part.measures, effective_signatures(part), strict=True)
        }
        if edit.measure_id in times:
            return times[edit.measure_id]
    message = "The bar is gone, so this cannot be undone."
    raise NothingToUndoError(message=message)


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
            message = "The note is gone, so this cannot be undone."
            raise NothingToUndoError(message=message)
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

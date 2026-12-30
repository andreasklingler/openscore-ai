"""What an undo says it took back, so that the user can make the change again."""

from dataclasses import dataclass
from itertools import chain

from app.domain.review.corrections.user.bar_change import BarAction
from app.domain.review.corrections.user.correction_undo import measures_of, voices_of
from app.domain.review.corrections.user.sign_undo import (
    dynamic_at_edit,
    end_of_spanner,
    measure_of,
    words_at_edit,
)
from app.domain.review.corrections.user.undo_basics import (
    NothingToUndoError,
)
from app.domain.review.model.edits.bar_edit_types import InsertBar, RemoveBar
from app.domain.review.model.edits.note_edit_types import (
    AddChordNote,
    InsertEvent,
    RemoveChordNote,
    RemoveEvent,
    ReplaceEvent,
)
from app.domain.review.model.edits.sign_edit_types import (
    MarkBesideNotes,
    SetArticulations,
    SetKeySignature,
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
)
from app.domain.review.model.records.undone_changes import (
    UndoneArticulations,
    UndoneBarChange,
    UndoneChange,
    UndoneChordNote,
    UndoneDynamic,
    UndoneInsertion,
    UndoneKeySignature,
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
    measure_and_voice_of,
)
from app.domain.score.basics.provenance import EventReading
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
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Score
from app.domain.score.views.effective_signatures import (
    EffectiveSignatures,
    effective_signatures,
)
from app.domain.score.views.playback_order import repeat_marks_of_parts


def undone_change(
    *, correction: RecordedDecision, shown_score: Score, saved_score: Score
) -> UndoneChange:
    """A whole changed bar is only named; of a note change, what redo needs is told."""
    if is_put_back(correction):
        return UndonePutBack(element_id=correction.accepted_edits[-1].element_id)
    if is_accepted_proposal(correction):
        # A proposal is about one voice of one bar.
        (voice_id,) = voices_of(correction)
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
    if isinstance(edit, InsertBar | RemoveBar):
        return _undone_bar_change(edit=edit, scores=scores)
    if is_sheet_mistake(correction):
        return UndoneMark(
            element_id=edit.element_id, restored=scores.shown_reading_of(edit.element_id)
        )
    if isinstance(edit, MarkBesideNotes):
        return _undone_sign(edit=edit, scores=scores)
    match edit:
        case SetLyrics() | SetArticulations():
            return _undone_annotation(edit=edit, scores=scores)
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


def _undone_bar_change(*, edit: InsertBar | RemoveBar, scores: "_UndoneScores") -> UndoneBarChange:
    restored = scores.shown_reading_of(edit.note_id)
    return UndoneBarChange(element_id=edit.note_id, restored=restored, action=_action_of(edit))


def _action_of(edit: InsertBar | RemoveBar) -> BarAction:
    if isinstance(edit, RemoveBar):
        return BarAction.REMOVE
    return BarAction.INSERT_AFTER if edit.is_after else BarAction.INSERT_BEFORE


def _undone_sign(
    *, edit: MarkBesideNotes, scores: "_UndoneScores"
) -> (
    UndoneDynamic
    | UndoneWords
    | UndoneRepeatSigns
    | UndoneTimeSignature
    | UndoneKeySignature
    | UndoneSpanner
):
    restored = scores.shown_reading_of(edit.element_id)
    if isinstance(edit, SetSpanner):
        return UndoneSpanner(
            element_id=edit.element_id,
            restored=restored,
            kind=edit.kind,
            undone_end_element_id=edit.end_element_id,
            restored_end_element_id=end_of_spanner(score=scores.shown, edit=edit),
        )
    if isinstance(edit, SetTimeSignature | SetKeySignature):
        return _undone_signature(edit=edit, restored=restored, shown_score=scores.shown)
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


def _undone_signature(
    *, edit: SetTimeSignature | SetKeySignature, restored: EventReading, shown_score: Score
) -> UndoneTimeSignature | UndoneKeySignature:
    shown = _shown_signatures(score=shown_score, measure_id=edit.measure_id)
    if isinstance(edit, SetKeySignature):
        return UndoneKeySignature(
            element_id=edit.element_id,
            restored=restored,
            undone_key_signature=edit.key_signature,
            restored_key_signature=shown.key_signature,
        )
    return UndoneTimeSignature(
        element_id=edit.element_id,
        restored=restored,
        undone_time_signature=edit.time_signature,
        restored_time_signature=shown.time_signature,
    )


def _shown_repeat_marks(*, score: Score, edit: SetRepeatSigns) -> RepeatMarks:
    measure = measure_of(score=score, measure_id=edit.measure_id)
    return repeat_marks_of_parts(score.parts)[measure.index]


def _shown_signatures(*, score: Score, measure_id: ElementId) -> EffectiveSignatures:
    for part in score.parts:
        signatures = {
            measure.element_id: in_force
            for measure, in_force in zip(part.measures, effective_signatures(part), strict=True)
        }
        if measure_id in signatures:
            return signatures[measure_id]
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
    voices = chain.from_iterable(measure.voices for measure in measures_of(score))
    for event in chain.from_iterable(voice.events for voice in voices):
        if element_id in (element.element_id for element in notes_and_rests_of_event(event)):
            return event
    return None


def _element_of(*, score: Score, element_id: ElementId) -> Note | Rest | None:
    elements = chain.from_iterable(map(notes_and_rests_of_measure, measures_of(score)))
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

"""The user's own correction of one note or rest.

It is stored like an accepted fix, so a page retry replays it and nothing the app or the AI
does later changes it.
"""

from dataclasses import dataclass
from itertools import chain, count
from typing import assert_never

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion, next_score_version
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.corrections.automatic.page_key_slip import correct_page_key_slips
from app.domain.review.corrections.user.annotation_changes import (
    AnnotationChange,
    ImpossibleCorrectionError,
    annotation_edit,
    changed_note_error,
)
from app.domain.review.corrections.user.key_change import (
    KeyChangeScores,
    KeySignatureChange,
    key_change_edits,
)
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.note_edits import (
    can_take_chord_note,
    first_unused_id,
    removal_edits,
    replacement_edits,
    stands_alone,
)
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.edits.note_edit_types import AddChordNote, InsertEvent, ReplaceEvent
from app.domain.review.model.edits.score_edit import ScoreEdit, voice_id_of_edit
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import (
    ACCEPTED_PROPOSAL_CHECK_NAME,
    SHEET_MISTAKE_CHECK_NAME,
    USER_CORRECTION_CHECK_NAME,
    RecordedDecision,
    sheet_mistake_element_ids,
)
from app.domain.score.basics.element_id import (
    ElementId,
    VoiceId,
    event_id_of_element,
    measure_and_voice_of,
    voice_id_of_element,
)
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import EventReading, RestReading
from app.domain.score.model.events import reading_of
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Score


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteCorrection:
    """What the user wants one note or rest to say.

    Attributes:
        element_id: The note or rest.
        expected: What the user saw there.
        replacement: What it has to say.
    """

    element_id: ElementId
    expected: EventReading
    replacement: EventReading


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteRemoval:
    """Take one note or rest out of its voice."""

    element_id: ElementId
    expected: EventReading
    """What the user saw."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteInsertion:
    """Add a note or rest after one the user saw."""

    element_id: ElementId
    """The note or rest it follows."""
    expected: EventReading
    content: EventReading


@dataclass(frozen=True, slots=True, kw_only=True)
class ChordNoteAddition:
    """Add a note to sound together with one the user saw."""

    element_id: ElementId
    expected: EventReading
    pitch: Pitch


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetMistake:
    """The note reads as written, but the sheet itself is wrong there."""

    element_id: ElementId
    expected: EventReading


UserNoteChange = (
    NoteCorrection
    | NoteRemoval
    | NoteInsertion
    | ChordNoteAddition
    | SheetMistake
    | AnnotationChange
    | KeySignatureChange
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmittedCorrection:
    """A correction and the score version the user made it on."""

    job_id: JobId
    correction: UserNoteChange
    seen_score_version: ScoreVersion


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredReview:
    """The current review as stored, which the shown score is made from."""

    saved_score: Score
    decisions: tuple[RecordedDecision, ...]
    resolutions: tuple[Resolution, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class CorrectedByUser:
    """The next score version and the record of the correction."""

    score: Score
    decision: RecordedDecision


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmittedEdits:
    """Edits of one voice the user takes over from a proposal, and the score version."""

    job_id: JobId
    edits: tuple[ScoreEdit, ...]
    seen_score_version: ScoreVersion


def accept_edits(*, review: StoredReview, submitted: SubmittedEdits) -> CorrectedByUser:
    """Take proposed edits over as the user's own correction, which locks the bar.

    Raises:
        ScoreVersionConflictError: If the edits no longer fit the score.
    """
    shown = apply_automatic_corrections(
        score=review.saved_score, decisions=review.decisions, resolutions=review.resolutions
    )
    last_edit = submitted.edits[-1]
    voice_id = voice_id_of_edit(last_edit)
    edits = (
        *_ai_edits_in_voices(voice_ids={voice_id}, ai_changes=shown.applied_ai_changes),
        *submitted.edits,
    )
    version = submitted.seen_score_version
    issue_id = IssueId(f"{ACCEPTED_PROPOSAL_CHECK_NAME}:{last_edit.element_id}:version{version}")
    record = _Record(job_id=submitted.job_id, issue_id=issue_id, seen_score_version=version)
    return _corrected_by_user(review=review, record=record, edits=edits)


def correct_note(*, review: StoredReview, submitted: SubmittedCorrection) -> CorrectedByUser:
    """A correction applies only if the note still says what the user saw.

    The AI's changes to the bars it touches are saved with it, because the AI changes nothing
    there afterwards and they would otherwise be gone.

    Raises:
        ScoreVersionConflictError: If the note is gone or says something else by now.
        ImpossibleCorrectionError: If one note of a chord is to become a rest or change length,
            or the only note or rest of a bar is to be removed.
    """
    correction = submitted.correction
    shown = apply_automatic_corrections(
        score=review.saved_score, decisions=review.decisions, resolutions=review.resolutions
    )
    if isinstance(correction, NoteCorrection):
        _require_chord_stays_whole(shown_score=shown.score, correction=correction)
    _require_note_says_what_was_seen(shown_score=shown.score, correction=correction)
    if isinstance(correction, SheetMistake):
        _require_not_marked_yet(decisions=review.decisions, mistake=correction)
    if isinstance(correction, NoteRemoval):
        _require_removable(shown_score=shown.score, removal=correction)
    version = submitted.seen_score_version
    user_edits = _user_edits(review=review, shown_score=shown.score, correction=correction)
    edits = (
        *_ai_edits_to_keep(user_edits=user_edits, ai_changes=shown.applied_ai_changes),
        *user_edits,
    )
    issue_id = IssueId(f"{_check_name_of(correction)}:{correction.element_id}:version{version}")
    record = _Record(job_id=submitted.job_id, issue_id=issue_id, seen_score_version=version)
    return _corrected_by_user(review=review, record=record, edits=edits)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Record:
    """What identifies the record of a correction."""

    job_id: JobId
    issue_id: IssueId
    seen_score_version: ScoreVersion


def _corrected_by_user(
    *, review: StoredReview, record: _Record, edits: tuple[ScoreEdit, ...]
) -> CorrectedByUser:
    decision = RecordedDecision(
        job_id=record.job_id,
        issue_id=record.issue_id,
        kind=DecisionKind.ACCEPT,
        seen_score_version=record.seen_score_version,
        produced_score_version=next_score_version(record.seen_score_version),
        accepted_edits=edits,
    )
    return CorrectedByUser(
        score=_score_with_edits(score=review.saved_score, edits=edits), decision=decision
    )


def _check_name_of(correction: UserNoteChange) -> str:
    if isinstance(correction, SheetMistake):
        return SHEET_MISTAKE_CHECK_NAME
    return USER_CORRECTION_CHECK_NAME


def _require_not_marked_yet(
    *, decisions: tuple[RecordedDecision, ...], mistake: SheetMistake
) -> None:
    """A second mark would survive the undo of the first one."""
    if mistake.element_id in sheet_mistake_element_ids(decisions):
        message = "This note is marked already."
        raise ImpossibleCorrectionError(message=message)


def _require_note_says_what_was_seen(*, shown_score: Score, correction: UserNoteChange) -> None:
    measures = chain.from_iterable(part.measures for part in shown_score.parts)
    for element in chain.from_iterable(map(notes_and_rests_of_measure, measures)):
        is_the_note = element.element_id == correction.element_id
        if is_the_note and reading_of(element) == correction.expected:
            return
    raise changed_note_error()


def _require_removable(*, shown_score: Score, removal: NoteRemoval) -> None:
    """A bar keeps at least one note or rest of a voice."""
    voice_id = voice_id_of_element(removal.element_id)
    measures = chain.from_iterable(part.measures for part in shown_score.parts)
    elements = chain.from_iterable(map(notes_and_rests_of_measure, measures))
    in_voice = [each for each in elements if voice_id_of_element(each.element_id) == voice_id]
    if len(in_voice) == 1:
        message = "The only note or rest of a bar cannot be removed; press R for a rest."
        raise ImpossibleCorrectionError(message=message)


def _user_edits(
    *, review: StoredReview, shown_score: Score, correction: UserNoteChange
) -> tuple[ScoreEdit, ...]:
    """What the user asked for, last, after what it takes along with it."""
    match correction:
        case NoteCorrection():
            return replacement_edits(
                score=shown_score,
                element_id=correction.element_id,
                replacement=correction.replacement,
            )
        case NoteRemoval():
            return removal_edits(score=shown_score, element_id=correction.element_id)
        case KeySignatureChange():
            slips = correct_page_key_slips(score=review.saved_score, decisions=review.decisions)
            scores = KeyChangeScores(
                shown=shown_score, saved=review.saved_score, slip_corrected=slips.score
            )
            return key_change_edits(scores=scores, change=correction)
        case _:
            return (_user_edit(review=review, shown_score=shown_score, correction=correction),)


def _user_edit(
    *,
    review: StoredReview,
    shown_score: Score,
    correction: SheetMistake | NoteInsertion | ChordNoteAddition | AnnotationChange,
) -> ScoreEdit:
    if isinstance(correction, AnnotationChange):
        # The shown note: only an AI change may have made it a note.
        return annotation_edit(shown_score=shown_score, change=correction)
    match correction:
        case SheetMistake():
            # What was written stays; the record keeps the mark and locks the bar.
            return ReplaceEvent(element_id=correction.element_id, replacement=correction.expected)
        case NoteInsertion():
            return _insertion_edit(review=review, insertion=correction)
        case ChordNoteAddition():
            return _chord_note_edit(review=review, shown_score=shown_score, addition=correction)
        case _:
            assert_never(correction)


def _insertion_edit(*, review: StoredReview, insertion: NoteInsertion) -> InsertEvent:
    voice_id = voice_id_of_element(insertion.element_id)
    measure_id, voice_number = measure_and_voice_of(voice_id)
    return InsertEvent(
        element_id=measure_id,
        voice_number=voice_number,
        event_id=_free_event_id(review=review, voice_id=voice_id),
        previous_element_id=insertion.element_id,
        content=insertion.content,
    )


def _chord_note_edit(
    *, review: StoredReview, shown_score: Score, addition: ChordNoteAddition
) -> AddChordNote:
    element_id = addition.element_id
    if not can_take_chord_note(score=shown_score, element_id=element_id, pitch=addition.pitch):
        message = "A note can join a note or a chord that does not have it yet."
        raise ImpossibleCorrectionError(message=message)
    event_id = event_id_of_element(element_id)
    candidates = (ElementId(f"{event_id}-n{number}") for number in count(1))
    note_id = first_unused_id(
        score=review.saved_score, decisions=review.decisions, candidates=candidates
    )
    return AddChordNote(element_id=element_id, note_id=note_id, pitch=addition.pitch)


def _free_event_id(*, review: StoredReview, voice_id: VoiceId) -> ElementId:
    """The lowest free id of the bar's voice.

    After an undo the same id is free again, so a redo makes the same note, and later changes
    of it can be redone too.
    """
    candidates = (ElementId(f"{voice_id}-own{number}") for number in count(1))
    return first_unused_id(
        score=review.saved_score, decisions=review.decisions, candidates=candidates
    )


def _require_chord_stays_whole(*, shown_score: Score, correction: NoteCorrection) -> None:
    """One note of a chord keeps the chord's length and cannot become a rest."""
    # A note left over from a chord keeps its id, yet is a note like any other.
    if stands_alone(score=shown_score, element_id=correction.element_id):
        return
    replacement = correction.replacement
    if isinstance(replacement, RestReading):
        message = "One note of a chord cannot become a rest."
        raise ImpossibleCorrectionError(message=message)
    if replacement.duration != correction.expected.duration:
        message = "All notes of a chord have the same length."
        raise ImpossibleCorrectionError(message=message)


def _ai_edits_to_keep(
    *, user_edits: tuple[ScoreEdit, ...], ai_changes: tuple[tuple[ScoreEdit, ...], ...]
) -> list[ScoreEdit]:
    """The AI's changes to the bars the user's edits lock.

    A dynamic, words or slur edit is of no voice, so it keeps none.
    """
    voice_ids = {voice_id_of_edit(edit) for edit in user_edits}
    return _ai_edits_in_voices(voice_ids=voice_ids, ai_changes=ai_changes)


def _ai_edits_in_voices(
    *, voice_ids: set[VoiceId | None], ai_changes: tuple[tuple[ScoreEdit, ...], ...]
) -> list[ScoreEdit]:
    """Every edit of each AI change that touches one of these bars of a voice."""
    edits: list[ScoreEdit] = []
    for change in ai_changes:
        if not voice_ids.isdisjoint(map(voice_id_of_edit, change)):
            edits.extend(change)
    return edits


def _score_with_edits(*, score: Score, edits: tuple[ScoreEdit, ...]) -> Score:
    edited_score = score
    for edit in edits:
        try:
            edited_score = apply_score_edit(score=edited_score, edit=edit)
        except StaleEditError as error:
            raise changed_note_error() from error
    return edited_score

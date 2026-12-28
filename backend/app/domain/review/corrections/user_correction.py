"""The user's own correction of one note or rest.

It is stored like an accepted fix, so a page retry replays it and nothing the app or the AI
does later changes it.
"""

from dataclasses import dataclass
from http import HTTPStatus
from itertools import chain

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import (
    ScoreVersion,
    ScoreVersionConflictError,
    next_score_version,
)
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.corrections.automatic_corrections import apply_automatic_corrections
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.decisions import DecisionKind
from app.domain.review.model.edits import ReplaceEvent, ScoreEdit, voice_id_of_edit
from app.domain.review.model.issue_id import IssueId
from app.domain.review.model.recorded_decisions import (
    USER_CORRECTION_CHECK_NAME,
    RecordedDecision,
)
from app.domain.review.rule_checks.rhythm.fix_candidates import reading_of
from app.domain.score.basics.element_id import (
    ElementId,
    event_id_of_element,
    voice_id_of_element,
)
from app.domain.score.basics.provenance import EventReading, RestReading
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Score
from app.domain.shared.errors import ErrorCode, OpenScoreError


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
class SubmittedCorrection:
    """A correction and the score version the user made it on."""

    job_id: JobId
    correction: NoteCorrection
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


class ImpossibleCorrectionError(OpenScoreError):
    """The score cannot hold what was asked for."""

    error_code = ErrorCode.INVALID_REQUEST
    http_status = HTTPStatus.UNPROCESSABLE_ENTITY


def correct_note(*, review: StoredReview, submitted: SubmittedCorrection) -> CorrectedByUser:
    """A correction applies only if the note still says what the user saw.

    The AI's changes to the bar of that voice are saved with it, because the AI changes nothing
    there afterwards and they would otherwise be gone.

    Raises:
        ScoreVersionConflictError: If the note is gone or says something else by now.
        ImpossibleCorrectionError: If one note of a chord is to become a rest or change length.
    """
    correction = submitted.correction
    _require_chord_stays_whole(correction)
    shown = apply_automatic_corrections(
        score=review.saved_score, decisions=review.decisions, resolutions=review.resolutions
    )
    _require_note_says_what_was_seen(shown_score=shown.score, correction=correction)
    edits = (
        *_ai_edits_in_voice_of(correction=correction, ai_changes=shown.applied_ai_changes),
        ReplaceEvent(element_id=correction.element_id, replacement=correction.replacement),
    )
    version = submitted.seen_score_version
    issue_id = IssueId(f"{USER_CORRECTION_CHECK_NAME}:{correction.element_id}:version{version}")
    decision = RecordedDecision(
        job_id=submitted.job_id,
        issue_id=issue_id,
        kind=DecisionKind.ACCEPT,
        seen_score_version=version,
        produced_score_version=next_score_version(version),
        accepted_edits=edits,
    )
    return CorrectedByUser(
        score=_score_with_edits(score=review.saved_score, edits=edits), decision=decision
    )


def _require_note_says_what_was_seen(*, shown_score: Score, correction: NoteCorrection) -> None:
    measures = chain.from_iterable(part.measures for part in shown_score.parts)
    for element in chain.from_iterable(map(notes_and_rests_of_measure, measures)):
        is_the_note = element.element_id == correction.element_id
        if is_the_note and reading_of(element) == correction.expected:
            return
    raise _changed_note_error()


def _require_chord_stays_whole(correction: NoteCorrection) -> None:
    """One note of a chord keeps the chord's length and cannot become a rest."""
    is_chord_note = event_id_of_element(correction.element_id) != correction.element_id
    if not is_chord_note:
        return
    replacement = correction.replacement
    if isinstance(replacement, RestReading):
        message = "One note of a chord cannot become a rest."
        raise ImpossibleCorrectionError(message=message)
    if replacement.duration != correction.expected.duration:
        message = "All notes of a chord have the same length."
        raise ImpossibleCorrectionError(message=message)


def _ai_edits_in_voice_of(
    *, correction: NoteCorrection, ai_changes: tuple[tuple[ScoreEdit, ...], ...]
) -> list[ScoreEdit]:
    """Every edit of each AI change that touches the corrected note's bar of its voice."""
    corrected_voice_id = voice_id_of_element(correction.element_id)
    edits: list[ScoreEdit] = []
    for change in ai_changes:
        if corrected_voice_id in map(voice_id_of_edit, change):
            edits.extend(change)
    return edits


def _score_with_edits(*, score: Score, edits: tuple[ScoreEdit, ...]) -> Score:
    edited_score = score
    for edit in edits:
        try:
            edited_score = apply_score_edit(score=edited_score, edit=edit)
        except StaleEditError as error:
            raise _changed_note_error() from error
    return edited_score


def _changed_note_error() -> ScoreVersionConflictError:
    message = "This note changed in the meantime; reload the review."
    return ScoreVersionConflictError(message=message)

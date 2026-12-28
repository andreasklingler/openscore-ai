"""The user's own correction of one note or rest.

It is stored like an accepted fix, so a page retry replays it and nothing the app or the AI
does later changes it.
"""

from dataclasses import dataclass
from itertools import chain

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import (
    ScoreVersion,
    ScoreVersionConflictError,
    next_score_version,
)
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.decisions import DecisionKind
from app.domain.review.model.edits import ReplaceEvent
from app.domain.review.model.issue_id import IssueId
from app.domain.review.model.recorded_decisions import RecordedDecision
from app.domain.review.rule_checks.rhythm.fix_candidates import reading_of
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import EventReading
from app.domain.score.model.measure import notes_and_rests_of_measure
from app.domain.score.model.score import Score

USER_CORRECTION_CHECK_NAME = "user_correction"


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
class CorrectionRequest:
    """A correction and the score version the user made it on."""

    job_id: JobId
    correction: NoteCorrection
    seen_score_version: ScoreVersion


@dataclass(frozen=True, slots=True, kw_only=True)
class CorrectedByUser:
    """The next score version and the record of the correction."""

    score: Score
    decision: RecordedDecision


def correct_note(
    *, saved_score: Score, shown_score: Score, request: CorrectionRequest
) -> CorrectedByUser:
    """A correction applies only if the note still says what the user saw.

    Args:
        saved_score: The current saved version, which the correction changes.
        shown_score: The score on the screen, with the automatic corrections.
        request: The correction.

    Raises:
        ScoreVersionConflictError: If the note is gone or says something else by now.
    """
    correction = request.correction
    _require_note_says_what_was_seen(shown_score=shown_score, correction=correction)
    edit = ReplaceEvent(element_id=correction.element_id, replacement=correction.replacement)
    try:
        corrected_score = apply_score_edit(score=saved_score, edit=edit)
    except StaleEditError as error:
        raise _changed_note_error() from error
    version = request.seen_score_version
    issue_id = IssueId(f"{USER_CORRECTION_CHECK_NAME}:{correction.element_id}:version{version}")
    decision = RecordedDecision(
        job_id=request.job_id,
        issue_id=issue_id,
        kind=DecisionKind.ACCEPT,
        seen_score_version=version,
        produced_score_version=next_score_version(version),
        accepted_edits=(edit,),
    )
    return CorrectedByUser(score=corrected_score, decision=decision)


def _require_note_says_what_was_seen(*, shown_score: Score, correction: NoteCorrection) -> None:
    measures = chain.from_iterable(part.measures for part in shown_score.parts)
    for element in chain.from_iterable(map(notes_and_rests_of_measure, measures)):
        is_the_note = element.element_id == correction.element_id
        if is_the_note and reading_of(element) == correction.expected:
            return
    raise _changed_note_error()


def _changed_note_error() -> ScoreVersionConflictError:
    message = "This note changed in the meantime; reload the review."
    return ScoreVersionConflictError(message=message)

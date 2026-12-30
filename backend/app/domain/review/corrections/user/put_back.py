"""Put one bar of one voice back to what it was before a change.

It is a correction of the user like any other: it locks the bar against the AI, a page retry
replays it and undo takes it back.
"""

from dataclasses import dataclass

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion, next_score_version
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.corrections.user.user_correction import (
    CorrectedByUser,
    ImpossibleCorrectionError,
    StoredReview,
)
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.model.edits.bar_edit_types import SetVoice
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import (
    USER_CORRECTION_CHECK_NAME,
    RecordedDecision,
)
from app.domain.score.basics.element_id import VoiceId, measure_and_voice_of
from app.domain.score.model.note_texts import note_texts
from app.domain.score.model.score import Score, voices_by_id


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmittedPutBack:
    """The bar of one voice to put back, and the score version the user saw."""

    job_id: JobId
    voice_id: VoiceId
    changed_in_version: ScoreVersion
    """The change to take back: the bar becomes what it was just before it."""
    seen_score_version: ScoreVersion


def put_back_bar(
    *, review: StoredReview, submitted: SubmittedPutBack, earlier_score: Score
) -> CorrectedByUser:
    """The bar of that voice becomes what `earlier_score` says there.

    Args:
        review: The current review, on the version the user saw.
        submitted: What the user asked for.
        earlier_score: The version before the change that is taken back.

    Raises:
        ImpossibleCorrectionError: If one of the two scores does not have the bar, or it
            reads like that already.
    """
    shown = apply_automatic_corrections(
        score=review.saved_score, decisions=review.decisions, resolutions=review.resolutions
    )
    earlier_voice = voices_by_id(earlier_score).get(submitted.voice_id)
    shown_voice = voices_by_id(shown.score).get(submitted.voice_id)
    if earlier_voice is None or shown_voice is None:
        message = "This bar cannot be put back."
        raise ImpossibleCorrectionError(message=message)
    if note_texts(earlier_voice) == note_texts(shown_voice):
        message = "The bar reads like this already."
        raise ImpossibleCorrectionError(message=message)
    measure_id, _ = measure_and_voice_of(submitted.voice_id)
    edits = [SetVoice(element_id=measure_id, voice=earlier_voice)]
    saved_voice = voices_by_id(review.saved_score)[submitted.voice_id]
    if shown_voice != saved_voice:
        # Saved with it, so the history can tell what the bar showed before. It comes first:
        # the last edit is the one the user chose.
        edits.insert(0, SetVoice(element_id=measure_id, voice=shown_voice))
    version = submitted.seen_score_version
    decision = RecordedDecision(
        job_id=submitted.job_id,
        issue_id=IssueId(f"{USER_CORRECTION_CHECK_NAME}:{measure_id}:version{version}"),
        kind=DecisionKind.ACCEPT,
        seen_score_version=version,
        produced_score_version=next_score_version(version),
        accepted_edits=tuple(edits),
    )
    score = apply_score_edit(score=review.saved_score, edit=edits[-1])
    return CorrectedByUser(score=score, decision=decision)

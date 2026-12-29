from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.review.corrections.put_back import SubmittedPutBack, put_back_bar
from app.domain.review.corrections.user_correction import (
    ImpossibleCorrectionError,
    StoredReview,
)
from app.domain.review.model.recorded_decisions import voices_corrected_by_user
from app.domain.score.basics.element_id import VoiceId
from app.domain.score.model.score import Score, voices_by_id
from tests.support.sample_scores import score_with_a_tie_into_a_rest

VOICE_ID = VoiceId("P1-pg1-m1-v1")


def _submitted() -> SubmittedPutBack:
    return SubmittedPutBack(
        job_id=JobId(uuid4()),
        voice_id=VOICE_ID,
        changed_in_version=FIRST_SCORE_VERSION,
        seen_score_version=FIRST_SCORE_VERSION,
    )


def _with_a_shorter_bar(score: Score) -> Score:
    part = score.parts[0]
    measure = part.measures[0]
    voice = measure.voices[0]
    shorter = replace(measure, voices=(replace(voice, events=voice.events[:1]),))
    return replace(score, parts=(replace(part, measures=(shorter, *part.measures[1:])),))


def test_a_put_back_bar_is_locked_like_a_correction() -> None:
    earlier = score_with_a_tie_into_a_rest()
    review = StoredReview(saved_score=_with_a_shorter_bar(earlier), decisions=(), resolutions=())

    corrected = put_back_bar(review=review, submitted=_submitted(), earlier_score=earlier)

    assert voices_by_id(corrected.score)[VOICE_ID] == voices_by_id(earlier)[VOICE_ID]
    assert voices_corrected_by_user((corrected.decision,)) == {VOICE_ID}


def test_a_bar_that_reads_like_that_already_is_refused() -> None:
    score = score_with_a_tie_into_a_rest()
    review = StoredReview(saved_score=score, decisions=(), resolutions=())

    with pytest.raises(ImpossibleCorrectionError):
        put_back_bar(review=review, submitted=_submitted(), earlier_score=score)

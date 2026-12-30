from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.review.corrections.user.put_back import SubmittedPutBack, put_back_bar
from app.domain.review.corrections.user.user_correction import (
    ImpossibleCorrectionError,
    StoredReview,
)
from app.domain.review.model.records.recorded_decisions import voices_corrected_by_user
from app.domain.score.basics.element_id import VoiceId
from app.domain.score.model.events import Note
from app.domain.score.model.measure import Voice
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


def _with_voice(*, score: Score, voice: Voice) -> Score:
    part = score.parts[0]
    measure = replace(part.measures[0], voices=(voice,))
    return replace(score, parts=(replace(part, measures=(measure, *part.measures[1:])),))


def _with_a_shorter_bar(score: Score) -> Score:
    voice = score.parts[0].measures[0].voices[0]
    return _with_voice(score=score, voice=replace(voice, events=voice.events[:1]))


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


def test_a_bar_that_differs_only_in_how_sure_the_reading_was_is_refused() -> None:
    score = score_with_a_tie_into_a_rest()
    measure = score.parts[0].measures[0]
    voice = measure.voices[0]
    note = voice.events[0]
    assert isinstance(note, Note)
    unsure = replace(note, provenance=replace(note.provenance, confidence=0.5))
    earlier_voice = replace(voice, events=(unsure, *voice.events[1:]))
    earlier = _with_voice(score=score, voice=earlier_voice)
    review = StoredReview(saved_score=score, decisions=(), resolutions=())

    with pytest.raises(ImpossibleCorrectionError):
        put_back_bar(review=review, submitted=_submitted(), earlier_score=earlier)

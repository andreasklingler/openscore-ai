from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.review.corrections.user.correction_undo import (
    NothingToUndoError,
    ScoresAroundCorrection,
    undo_correction,
)
from app.domain.review.corrections.user.redo_information import undone_note
from app.domain.review.corrections.user.user_correction import (
    CorrectedByUser,
    NoteCorrection,
    StoredReview,
    SubmittedCorrection,
    correct_note,
)
from app.domain.review.handling.score_replacement import score_with_measure_replaced
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.review.ai_solving.builders import two_part_score


def _reading(step: Step) -> NoteReading:
    return NoteReading(pitch=Pitch(step=step, alteration=0, octave=4), duration=QUARTER)


def _correct_second_note() -> CorrectedByUser:
    correction = NoteCorrection(
        element_id=element_id_from_text("P1-pg1-m1-v1-e2"),
        expected=_reading(Step.D),
        replacement=_reading(Step.A),
    )
    return correct_note(
        review=StoredReview(saved_score=two_part_score(), decisions=(), resolutions=()),
        submitted=SubmittedCorrection(
            job_id=JobId(uuid4()),
            correction=correction,
            seen_score_version=FIRST_SCORE_VERSION,
        ),
    )


def test_a_bar_that_changed_again_is_not_undone() -> None:
    corrected = _correct_second_note()
    changed_again = ScoresAroundCorrection(
        current=two_part_score(), before=two_part_score(), after=corrected.score
    )

    with pytest.raises(NothingToUndoError):
        undo_correction(scores=changed_again, correction=corrected.decision)


def test_an_undo_answers_although_the_note_is_no_longer_shown() -> None:
    corrected = _correct_second_note()
    saved_score = two_part_score()
    measure = saved_score.parts[0].measures[0]
    voice = measure.voices[0]
    shorter_voice = replace(voice, events=voice.events[:1])
    shown_score = score_with_measure_replaced(
        score=saved_score, new_measure=replace(measure, voices=(shorter_voice,))
    )

    note = undone_note(
        correction=corrected.decision, shown_score=shown_score, saved_score=saved_score
    )

    assert note.restored == _reading(Step.D)

from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.placement.merging import MergeRequest, PagePlacement, merged_score
from app.domain.review.corrections.user.annotation_changes import RepeatChange
from app.domain.review.corrections.user.correction_undo import (
    NothingToUndoError,
    ScoresAroundCorrection,
    undo_correction,
)
from app.domain.review.corrections.user.user_correction import (
    CorrectedByUser,
    StoredReview,
    SubmittedCorrection,
    correct_note,
)
from app.domain.review.handling.score_replacement import score_with_measure_replaced
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.marks.repeats import NO_REPEAT_MARKS, RepeatMarks
from app.domain.score.model.score import Score
from app.domain.score.model.source_scores import score_as_source
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.placement.sample_scans import Bar, score_of_parts
from tests.unit.domain.review.ai_solving.builders import two_part_score

END_REPEAT = RepeatMarks(ends_repeat=True)
FIRST_NOTE = element_id_from_text("P1-pg1-m1-v1-e1")


def _with_end_repeat_in_the_second_part(score: Score) -> Score:
    measure = score.parts[1].measures[0]
    return score_with_measure_replaced(
        score=score, new_measure=replace(measure, repeat_marks=END_REPEAT)
    )


def _set_signs(*, score: Score, seen: RepeatMarks, wanted: RepeatMarks) -> CorrectedByUser:
    reading = NoteReading(pitch=Pitch(step=Step.C, alteration=0, octave=4), duration=QUARTER)
    change = RepeatChange(
        element_id=FIRST_NOTE,
        expected=reading,
        expected_repeat_marks=seen,
        repeat_marks=wanted,
    )
    return correct_note(
        review=StoredReview(saved_score=score, decisions=(), resolutions=()),
        submitted=SubmittedCorrection(
            job_id=JobId(uuid4()), correction=change, seen_score_version=FIRST_SCORE_VERSION
        ),
    )


def _signs_of_first_bars(score: Score) -> list[RepeatMarks]:
    return [part.measures[0].repeat_marks for part in score.parts]


def test_repeat_signs_are_set_in_every_part() -> None:
    wanted = RepeatMarks(starts_repeat=True, ending_numbers=(2,))

    corrected = _set_signs(score=two_part_score(), seen=NO_REPEAT_MARKS, wanted=wanted)

    assert _signs_of_first_bars(corrected.score) == [wanted, wanted]


def test_an_undo_gives_each_part_back_the_signs_it_had() -> None:
    before = _with_end_repeat_in_the_second_part(two_part_score())
    corrected = _set_signs(score=before, seen=END_REPEAT, wanted=NO_REPEAT_MARKS)
    scores = ScoresAroundCorrection(current=corrected.score, before=before, after=corrected.score)

    undone = undo_correction(scores=scores, correction=corrected.decision)

    assert _signs_of_first_bars(undone.score) == [NO_REPEAT_MARKS, END_REPEAT]


def _with_a_scan_page_in_front(score: Score) -> Score:
    bars = (Bar(steps="CDE"),)
    scan = score_as_source(score=score_of_parts(bars, bars), source_number=2)
    request = MergeRequest(
        scan_score=scan,
        placements=(PagePlacement(page_number=1, first_bar_index=0, replaced_bar_count=0),),
        job_page_count=1,
        corrected_voice_ids=frozenset(),
    )
    return merged_score(score=score, request=request)


def test_an_undo_finds_the_bar_again_after_a_scan_added_one_before_it() -> None:
    before = _with_end_repeat_in_the_second_part(two_part_score())
    corrected = _set_signs(score=before, seen=END_REPEAT, wanted=NO_REPEAT_MARKS)
    grown = _with_a_scan_page_in_front(corrected.score)
    scores = ScoresAroundCorrection(current=grown, before=before, after=corrected.score)

    undone = undo_correction(scores=scores, correction=corrected.decision)

    assert [part.measures[1].repeat_marks for part in undone.score.parts] == [
        NO_REPEAT_MARKS,
        END_REPEAT,
    ]
    assert _signs_of_first_bars(undone.score) == [NO_REPEAT_MARKS, NO_REPEAT_MARKS]


def test_an_undo_is_refused_when_a_scan_removed_the_bar() -> None:
    before = two_part_score()
    corrected = _set_signs(score=before, seen=NO_REPEAT_MARKS, wanted=END_REPEAT)
    without_the_bar = replace(
        corrected.score,
        parts=tuple(
            replace(part, measures=(replace(part.measures[1], index=0),))
            for part in corrected.score.parts
        ),
    )
    scores = ScoresAroundCorrection(current=without_the_bar, before=before, after=corrected.score)

    with pytest.raises(NothingToUndoError):
        undo_correction(scores=scores, correction=corrected.decision)

from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.review.corrections.user.annotation_changes import TimeSignatureChange
from app.domain.review.corrections.user.correction_undo import (
    NothingToUndoError,
    ScoresAroundCorrection,
    undo_correction,
)
from app.domain.review.corrections.user.redo_information import undone_change
from app.domain.review.corrections.user.user_correction import (
    CorrectedByUser,
    StoredReview,
    SubmittedCorrection,
    correct_note,
)
from app.domain.score.basics.element_id import ElementId, element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import effective_signatures
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.placement.sample_scans import Bar, score_of_parts

TWO_FOUR = TimeSignature(beats=2, beat_unit=4)
THREE_FOUR = TimeSignature(beats=3, beat_unit=4)
FOUR_FOUR = TimeSignature(beats=4, beat_unit=4)
FIRST_NOTE = element_id_from_text("P1-pg1-m1-v1-e1")
SECOND_BAR_NOTE = element_id_from_text("P1-pg1-m2-v1-e1")


def _with_times(part: Part, times: tuple[TimeSignature | None, ...]) -> Part:
    measures = tuple(
        replace(measure, printed_time_signature=time)
        for measure, time in zip(part.measures, times, strict=True)
    )
    return replace(part, measures=measures)


def _score(times: tuple[TimeSignature | None, ...]) -> Score:
    bars = tuple(Bar(steps="C") for _ in times)
    score = score_of_parts(bars, bars)
    return replace(score, parts=tuple(_with_times(part, times) for part in score.parts))


def _printed_times(score: Score) -> list[list[TimeSignature | None]]:
    return [[measure.printed_time_signature for measure in part.measures] for part in score.parts]


def _set_time(*, score: Score, note: ElementId, wanted: TimeSignature) -> CorrectedByUser:
    bar_index = 0 if note == FIRST_NOTE else 1
    seen = effective_signatures(score.parts[0])[bar_index].time_signature
    reading = NoteReading(pitch=Pitch(step=Step.C, alteration=0, octave=4), duration=QUARTER)
    change = TimeSignatureChange(
        element_id=note,
        expected=reading,
        expected_time_signature=seen,
        time_signature=wanted,
    )
    return correct_note(
        review=StoredReview(saved_score=score, decisions=(), resolutions=()),
        submitted=SubmittedCorrection(
            job_id=JobId(uuid4()), correction=change, seen_score_version=FIRST_SCORE_VERSION
        ),
    )


def test_the_new_time_holds_in_every_part_and_later_changes_stay() -> None:
    score = _score((FOUR_FOUR, None, TWO_FOUR, None))

    corrected = _set_time(score=score, note=FIRST_NOTE, wanted=THREE_FOUR)

    expected = [THREE_FOUR, None, TWO_FOUR, None]
    assert _printed_times(corrected.score) == [expected, expected]


def test_setting_a_time_twice_keeps_a_later_change_of_the_sheet() -> None:
    score = _score((FOUR_FOUR, None, THREE_FOUR))
    first = _set_time(score=score, note=FIRST_NOTE, wanted=THREE_FOUR)

    second = _set_time(score=first.score, note=FIRST_NOTE, wanted=TWO_FOUR)

    assert _printed_times(second.score)[0] == [TWO_FOUR, None, THREE_FOUR]


def test_a_time_only_one_part_is_missing_can_be_set() -> None:
    score = _score((FOUR_FOUR,))
    misread = replace(score, parts=(score.parts[0], _with_times(score.parts[1], (TWO_FOUR,))))

    corrected = _set_time(score=misread, note=FIRST_NOTE, wanted=FOUR_FOUR)

    assert _printed_times(corrected.score) == [[FOUR_FOUR], [FOUR_FOUR]]


def test_the_time_that_holds_before_the_bar_is_not_printed_again() -> None:
    score = _score((FOUR_FOUR, THREE_FOUR, None))

    corrected = _set_time(score=score, note=SECOND_BAR_NOTE, wanted=FOUR_FOUR)

    assert _printed_times(corrected.score)[0] == [FOUR_FOUR, None, None]


def test_an_undo_prints_what_was_there_before() -> None:
    before = _score((FOUR_FOUR, None, FOUR_FOUR))
    corrected = _set_time(score=before, note=SECOND_BAR_NOTE, wanted=THREE_FOUR)
    scores = ScoresAroundCorrection(current=corrected.score, before=before, after=corrected.score)

    undone = undo_correction(scores=scores, correction=corrected.decision)

    assert _printed_times(undone.score) == _printed_times(before)


def test_an_undo_is_refused_when_the_note_is_gone() -> None:
    before = _score((FOUR_FOUR,))
    corrected = _set_time(score=before, note=FIRST_NOTE, wanted=THREE_FOUR)
    bars = (Bar(steps="", page_number=1),)
    without_the_note = score_of_parts(bars, bars)

    with pytest.raises(NothingToUndoError):
        undone_change(
            correction=corrected.decision,
            shown_score=without_the_note,
            saved_score=without_the_note,
        )


def test_an_undo_is_refused_when_the_time_changed_again() -> None:
    before = _score((FOUR_FOUR, None))
    corrected = _set_time(score=before, note=FIRST_NOTE, wanted=THREE_FOUR)
    changed_again = _set_time(score=corrected.score, note=FIRST_NOTE, wanted=TWO_FOUR)
    scores = ScoresAroundCorrection(
        current=changed_again.score, before=before, after=corrected.score
    )

    with pytest.raises(NothingToUndoError):
        undo_correction(scores=scores, correction=corrected.decision)

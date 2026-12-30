from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.review.corrections.user.annotation_changes import ImpossibleCorrectionError
from app.domain.review.corrections.user.bar_change import BarAction, BarStructureChange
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
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.model.events import Note
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.placement.sample_scans import Bar, score_of_parts

FOUR_FOUR = TimeSignature(beats=4, beat_unit=4)


def _score(*, bar_count: int) -> Score:
    bars = tuple(Bar(steps="C") for _ in range(bar_count))
    return score_of_parts(bars, bars)


def _change(*, score: Score, bar_number: int, action: BarAction) -> CorrectedByUser:
    change = BarStructureChange(
        element_id=element_id_from_text(f"P1-pg1-m{bar_number}-v1-e1"),
        expected=NoteReading(pitch=Pitch(step=Step.C, alteration=0, octave=4), duration=QUARTER),
        action=action,
    )
    return correct_note(
        review=StoredReview(saved_score=score, decisions=(), resolutions=()),
        submitted=SubmittedCorrection(
            job_id=JobId(uuid4()), correction=change, seen_score_version=FIRST_SCORE_VERSION
        ),
    )


def _bar_ids(score: Score) -> list[list[str]]:
    return [[measure.element_id for measure in part.measures] for part in score.parts]


def _with_first_bar(score: Score, measure: Measure) -> Score:
    parts = tuple(
        replace(part, measures=(measure, *part.measures[1:])) if index == 0 else part
        for index, part in enumerate(score.parts)
    )
    return replace(score, parts=parts)


def test_a_bar_of_rests_is_added_to_every_part() -> None:
    corrected = _change(score=_score(bar_count=2), bar_number=1, action=BarAction.INSERT_AFTER)

    assert _bar_ids(corrected.score) == [
        ["P1-pg1-m1", "P1-pg1-m901", "P1-pg1-m2"],
        ["P2-pg1-m1", "P2-pg1-m901", "P2-pg1-m2"],
    ]
    assert [measure.index for measure in corrected.score.parts[1].measures] == [0, 1, 2]


def test_a_bar_added_at_the_start_takes_over_the_signs() -> None:
    score = _score(bar_count=1)
    first = score.parts[0].measures[0]
    score = _with_first_bar(score, replace(first, printed_time_signature=FOUR_FOUR))

    corrected = _change(score=score, bar_number=1, action=BarAction.INSERT_BEFORE)

    measures = corrected.score.parts[0].measures
    assert [measure.printed_time_signature for measure in measures] == [FOUR_FOUR, None]


def test_a_removed_bar_leaves_its_signs_and_its_tie_behind() -> None:
    score = _score(bar_count=3)
    first, second, third = score.parts[0].measures
    note = first.voices[0].events[0]
    assert isinstance(note, Note)
    tied_voice = replace(first.voices[0], events=(replace(note, tied_to_next=True),))
    measures = (
        replace(first, voices=(tied_voice,)),
        replace(
            second,
            printed_time_signature=FOUR_FOUR,
            repeat_marks=RepeatMarks(starts_repeat=True),
        ),
        third,
    )
    parts = (replace(score.parts[0], measures=measures), score.parts[1])

    corrected = _change(score=replace(score, parts=parts), bar_number=2, action=BarAction.REMOVE)

    kept_first, taken_over = corrected.score.parts[0].measures
    kept_note = kept_first.voices[0].events[0]
    assert isinstance(kept_note, Note)
    assert not kept_note.tied_to_next
    assert taken_over.printed_time_signature == FOUR_FOUR
    assert taken_over.repeat_marks.starts_repeat


def test_the_only_bar_stays() -> None:
    with pytest.raises(ImpossibleCorrectionError):
        _change(score=_score(bar_count=1), bar_number=1, action=BarAction.REMOVE)


def test_an_undo_gives_back_the_removed_bar() -> None:
    before = _score(bar_count=2)
    corrected = _change(score=before, bar_number=2, action=BarAction.REMOVE)
    scores = ScoresAroundCorrection(current=corrected.score, before=before, after=corrected.score)

    undone = undo_correction(scores=scores, correction=corrected.decision)

    assert undone.score == before


def test_an_undo_is_refused_once_the_score_changed() -> None:
    before = _score(bar_count=2)
    corrected = _change(score=before, bar_number=2, action=BarAction.REMOVE)
    scores = ScoresAroundCorrection(current=before, before=before, after=corrected.score)

    with pytest.raises(NothingToUndoError):
        undo_correction(scores=scores, correction=corrected.decision)

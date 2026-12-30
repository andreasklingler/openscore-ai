from dataclasses import replace
from uuid import UUID

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion, next_score_version
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.replay import replay_accepted_decisions
from app.domain.review.model.edits.bar_edit_types import SetPrintedKeySignature, SetVoice
from app.domain.review.model.edits.note_edit_types import RemoveTie
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.signatures import KeySignature
from tests.support.sample_scores import score_with_a_tie_into_a_rest

JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000001"))
REMOVE_THE_TIE = RemoveTie(element_id=ElementId("P1-pg1-m1-v1-e1"))
PRINT_D_MAJOR = SetPrintedKeySignature(
    element_id=ElementId("P1-pg1-m1"), key_signature=KeySignature(fifths=2)
)
# An event on page 2, which the sample score does not have: the edit no longer fits.
REMOVE_A_TIE_ON_A_MISSING_PAGE = RemoveTie(element_id=ElementId("P1-pg2-m1-v1-e1"))


def accept(*, issue_id: str, edits: tuple[ScoreEdit, ...], seen: int) -> RecordedDecision:
    seen_score_version = ScoreVersion(seen)
    return RecordedDecision(
        job_id=JOB_ID,
        issue_id=IssueId(issue_id),
        kind=DecisionKind.ACCEPT,
        seen_score_version=seen_score_version,
        produced_score_version=next_score_version(seen_score_version),
        accepted_edits=edits,
    )


def keep(*, issue_id: str, seen: int) -> RecordedDecision:
    return RecordedDecision(
        job_id=JOB_ID,
        issue_id=IssueId(issue_id),
        kind=DecisionKind.KEEP,
        seen_score_version=ScoreVersion(seen),
        produced_score_version=None,
        accepted_edits=(),
    )


def test_without_decisions_the_score_stays_as_assembled() -> None:
    score = score_with_a_tie_into_a_rest()

    replay = replay_accepted_decisions(score=score, decisions=())

    assert replay.score == score
    assert replay.stale_decisions == ()


def test_accepted_edits_are_applied_in_decision_order() -> None:
    score = score_with_a_tie_into_a_rest()
    decisions = (
        accept(issue_id="tie_target:tie", edits=(REMOVE_THE_TIE,), seen=1),
        accept(issue_id="key:key", edits=(PRINT_D_MAJOR,), seen=2),
    )

    replay = replay_accepted_decisions(score=score, decisions=decisions)

    score_without_tie = apply_score_edit(score=score, edit=REMOVE_THE_TIE)
    expected_score = apply_score_edit(score=score_without_tie, edit=PRINT_D_MAJOR)
    assert replay.score == expected_score
    assert replay.stale_decisions == ()


def test_keep_decisions_change_nothing() -> None:
    score = score_with_a_tie_into_a_rest()

    replay = replay_accepted_decisions(
        score=score, decisions=(keep(issue_id="tie_target:tie", seen=1),)
    )

    assert replay.score == score
    assert replay.stale_decisions == ()


def test_a_decision_whose_edit_no_longer_fits_is_stale_and_the_rest_still_apply() -> None:
    score = score_with_a_tie_into_a_rest()
    stale_decision = accept(
        issue_id="tie_target:gone", edits=(REMOVE_A_TIE_ON_A_MISSING_PAGE,), seen=1
    )
    fitting_decision = accept(issue_id="tie_target:tie", edits=(REMOVE_THE_TIE,), seen=2)

    replay = replay_accepted_decisions(score=score, decisions=(stale_decision, fitting_decision))

    assert replay.score == apply_score_edit(score=score, edit=REMOVE_THE_TIE)
    assert replay.stale_decisions == (stale_decision,)


def test_a_decision_with_one_stale_edit_applies_none_of_its_edits() -> None:
    score = score_with_a_tie_into_a_rest()
    half_stale_decision = accept(
        issue_id="key:key", edits=(PRINT_D_MAJOR, REMOVE_A_TIE_ON_A_MISSING_PAGE), seen=1
    )

    replay = replay_accepted_decisions(score=score, decisions=(half_stale_decision,))

    assert replay.score == score
    assert replay.stale_decisions == (half_stale_decision,)


def test_a_put_back_bar_is_replayed() -> None:
    score = score_with_a_tie_into_a_rest()
    measure = score.parts[0].measures[0]
    voice = replace(measure.voices[0], events=measure.voices[0].events[:1])
    edit = SetVoice(element_id=measure.element_id, voice=voice)
    decisions = (accept(issue_id="user_correction:bar:version1", edits=(edit,), seen=1),)

    replay = replay_accepted_decisions(score=score, decisions=decisions)

    assert replay.score.parts[0].measures[0].voices == (voice,)
    assert replay.stale_decisions == ()

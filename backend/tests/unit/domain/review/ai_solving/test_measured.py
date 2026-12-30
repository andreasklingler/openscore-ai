from dataclasses import replace
from uuid import uuid4

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.doubts import can_be_judged, doubtful_bars
from app.domain.review.ai_solving.measured import PageEvidence, resolutions_checked_against_page
from app.domain.review.ai_solving.proof import AI_SUGGESTION_CHECK_NAME, HarmonyProof
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.comparisons.twin_check import TWIN_PASSAGE_CHECK_NAME
from app.domain.review.corrections.automatic.automatic_corrections import marked_element_ids
from app.domain.review.harmony.findings import HarmonyFinding, HarmonyFindingKind
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.issue_id import IssueId, issue_id_for_element
from app.domain.review.model.issues.review_issue import ReviewIssue, SuggestedFix
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    change_to_e,
    issue_about,
    two_part_score,
)

_DOUBT_ANSWER = Resolution(
    element_id=SOPRANO_NOTE,
    issue_id=issue_about(SOPRANO_NOTE).issue_id,
    edits=(),
    certainty=Certainty.SURE,
)


def _sheet_answer(edit: ScoreEdit) -> Resolution:
    return replace(_DOUBT_ANSWER, edits=(edit,), sheet_source_number=1)


def _checked(*, measured: ReplaceEvent | None, answer: Resolution = _DOUBT_ANSWER) -> Resolution:
    """The AI's sure answer about the soprano's first C; the alto sings an E at that moment."""
    issues = ()
    if measured is not None:
        fix = SuggestedFix(description="Change", edits=(measured,))
        issues = (issue_about(SOPRANO_NOTE, fixes=(fix,)),)
    read_c = NoteReading(pitch=Pitch(step=Step.C, alteration=0, octave=4), duration=QUARTER)
    evidence = PageEvidence(
        issues=issues,
        read_notes={SOPRANO_NOTE: read_c},
        other_parts=HarmonyProof(
            score=two_part_score(), edited_element_ids=frozenset(), locked_voice_ids=frozenset()
        ),
    )
    (checked,) = resolutions_checked_against_page(resolutions=(answer,), evidence=evidence)
    return checked


def test_the_measured_pitch_another_part_sings_wins_over_the_ai() -> None:
    checked = _checked(measured=change_to_e())

    corrections = apply_ai_resolutions(
        score=two_part_score(), resolutions=(checked,), user_changes=UserChanges()
    )

    assert checked.edits == (change_to_e(),)
    assert set(corrections.measured_element_ids_by_issue.values()) == {frozenset({SOPRANO_NOTE})}


def test_a_measured_pitch_no_other_part_sings_changes_nothing() -> None:
    checked = _checked(measured=change_to_d())

    assert checked.edits == ()
    assert not checked.is_measured


def test_a_sheet_change_the_page_does_not_confirm_is_left_to_the_user() -> None:
    checked = _checked(measured=None, answer=_sheet_answer(change_to_d()))

    assert checked.is_left_to_user


def test_a_sheet_change_the_page_measures_the_same_stays_silent() -> None:
    checked = _checked(measured=change_to_d(), answer=_sheet_answer(change_to_d()))

    assert not checked.is_left_to_user


def _twin_issue() -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name=TWIN_PASSAGE_CHECK_NAME, target_id=SOPRANO_NOTE, finding_key="twin"
    )
    return replace(issue_about(SOPRANO_NOTE), check_name=TWIN_PASSAGE_CHECK_NAME, issue_id=issue_id)


def test_a_twin_passage_doubt_is_not_put_to_the_ai() -> None:
    assert not can_be_judged(_twin_issue())


def _decision(issue_id: IssueId) -> RecordedDecision:
    return RecordedDecision(
        job_id=JobId(uuid4()),
        issue_id=issue_id,
        kind=DecisionKind.KEEP,
        seen_score_version=ScoreVersion(1),
        produced_score_version=None,
        accepted_edits=(),
    )


def test_a_measured_note_is_marked_until_the_user_decides_on_it() -> None:
    corrections = apply_ai_resolutions(
        score=two_part_score(),
        resolutions=(_checked(measured=change_to_e()),),
        user_changes=UserChanges(),
    )
    (entry,) = corrections.issues

    undecided = marked_element_ids(score=two_part_score(), decisions=(), corrections=corrections)
    kept = marked_element_ids(
        score=two_part_score(),
        decisions=(_decision(entry.issue_id),),
        corrections=corrections,
    )

    assert undecided == {SOPRANO_NOTE}
    assert kept == frozenset()


def test_an_answer_about_something_else_than_the_pitch_is_not_outweighed() -> None:
    tie_issue_id = issue_id_for_element(
        check_name="tie_target", target_id=SOPRANO_NOTE, finding_key="tie"
    )

    checked = _checked(measured=change_to_e(), answer=replace(_DOUBT_ANSWER, issue_id=tie_issue_id))

    assert checked.issue_id == tie_issue_id
    assert checked.edits == ()


def test_an_unconfirmed_sheet_change_of_the_second_round_is_offered_as_a_case() -> None:
    checked = _checked(measured=None, answer=replace(_sheet_answer(change_to_e()), issue_id=None))

    corrections = apply_ai_resolutions(
        score=two_part_score(), resolutions=(checked,), user_changes=UserChanges()
    )

    assert [entry.check_name for entry in corrections.issues] == [AI_SUGGESTION_CHECK_NAME]


def test_a_note_with_a_twin_passage_doubt_is_not_asked_about_after_a_harmony_finding() -> None:
    finding = HarmonyFinding(
        element_id=SOPRANO_NOTE, measure_index=0, kind=HarmonyFindingKind.OUTSIDE_CHORD
    )

    bars = doubtful_bars(score=two_part_score(), issues=(_twin_issue(),), findings=(finding,))

    assert bars == ()

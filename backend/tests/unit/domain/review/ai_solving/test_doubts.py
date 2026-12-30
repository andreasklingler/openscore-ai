from dataclasses import replace

from app.domain.review.ai_solving.doubts import doubtful_bars
from app.domain.review.harmony.findings import HarmonyFinding, HarmonyFindingKind
from app.domain.review.model.issues.issue_id import issue_id_for_element
from app.domain.review.model.issues.review_issue import BROKEN_WORDS_CHECK_NAME, SuggestedFix
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Step
from tests.unit.domain.review.ai_solving.builders import (
    ALTO_NOTE,
    SOPRANO_NOTE,
    change_to_d,
    issue_about,
    two_part_score,
)


def _finding(element_id: str) -> HarmonyFinding:
    return HarmonyFinding(
        element_id=element_id_from_text(element_id),
        measure_index=0,
        kind=HarmonyFindingKind.OUTSIDE_CHORD,
    )


def test_issues_and_harmony_findings_of_a_bar_are_numbered_together() -> None:
    (bar,) = doubtful_bars(
        score=two_part_score(),
        issues=(issue_about(SOPRANO_NOTE),),
        findings=(_finding(ALTO_NOTE),),
    )

    assert bar.measure_index == 0
    assert [(doubt.number, doubt.element_id) for doubt in bar.doubts] == [
        (1, SOPRANO_NOTE),
        (2, ALTO_NOTE),
    ]
    assert bar.doubts[1].issue is None
    assert bar.doubts[1].description == "The note does not fit the chord of the other parts."


def test_a_finding_about_a_note_with_an_issue_adds_nothing() -> None:
    (bar,) = doubtful_bars(
        score=two_part_score(),
        issues=(issue_about(SOPRANO_NOTE),),
        findings=(_finding(SOPRANO_NOTE),),
    )

    assert len(bar.doubts) == 1


def test_a_note_comes_with_the_notes_one_step_off() -> None:
    (bar,) = doubtful_bars(score=two_part_score(), issues=(), findings=(_finding(SOPRANO_NOTE),))

    pitches = bar.doubts[0].neighbour_pitches

    assert [(pitch.step, pitch.octave) for pitch in pitches] == [(Step.D, 4), (Step.B, 3)]


def test_an_issue_with_a_fix_the_ai_cannot_choose_is_not_judged() -> None:
    within = SuggestedFix(description="In the bar", edits=(change_to_d(),))
    across = SuggestedFix(
        description="Over two bars", edits=(change_to_d(), change_to_d("P1-pg1-m2-v1-e1"))
    )

    bars = doubtful_bars(
        score=two_part_score(),
        issues=(issue_about(SOPRANO_NOTE, fixes=(within, across)),),
        findings=(),
    )

    assert bars == ()


def test_a_settled_issue_is_no_doubt() -> None:
    settled = replace(issue_about(SOPRANO_NOTE), is_settled=True)

    assert doubtful_bars(score=two_part_score(), issues=(settled,), findings=()) == ()


def test_a_case_about_words_leaves_the_question_about_the_pitch() -> None:
    words_case = replace(
        issue_about(SOPRANO_NOTE),
        check_name=BROKEN_WORDS_CHECK_NAME,
        issue_id=issue_id_for_element(
            check_name=BROKEN_WORDS_CHECK_NAME,
            target_id=element_id_from_text(SOPRANO_NOTE),
            finding_key="verse1-unfinished",
        ),
    )

    (bar,) = doubtful_bars(
        score=two_part_score(), issues=(words_case,), findings=(_finding(SOPRANO_NOTE),)
    )

    assert [doubt.issue for doubt in bar.doubts] == [None]

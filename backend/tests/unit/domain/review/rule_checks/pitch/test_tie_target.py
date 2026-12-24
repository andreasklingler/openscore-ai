from dataclasses import replace

from app.domain.review.model.edits import (
    RemoveTie,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.review.rule_checks.pitch.tie_target import (
    check_tie_target,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.model.events import (
    Event,
    Note,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Score,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    context_with_failed_pages,
    full_measure,
    measure_on_page,
    measure_with_events,
    quarter_note,
    quarter_rest,
    score_of,
)

TIED_NOTE_ID = ElementId("P1-pg1-m1-v1-e4")
D_4 = Pitch(step=Step.D, alteration=0, octave=4)


def _first_measure_ending_with_tie() -> Measure:
    events = (
        quarter_note("P1-pg1-m1-v1-e1"),
        quarter_note("P1-pg1-m1-v1-e2"),
        quarter_note("P1-pg1-m1-v1-e3"),
        replace(quarter_note(TIED_NOTE_ID), tied_to_next=True),
    )
    return measure_with_events(index=0, events=events)


def _second_measure_starting_with(first_event: Event) -> Measure:
    events = (
        first_event,
        quarter_note("P1-pg1-m2-v1-e2"),
        quarter_note("P1-pg1-m2-v1-e3"),
        quarter_note("P1-pg1-m2-v1-e4"),
    )
    return measure_with_events(index=1, events=events)


def _tie_into(first_event: Event) -> Score:
    return score_of(_first_measure_ending_with_tie(), _second_measure_starting_with(first_event))


def test_tie_to_the_same_pitch_over_the_bar_line_is_fine() -> None:
    context = context_of(_tie_into(quarter_note("P1-pg1-m2-v1-e1")))

    issues = check_tie_target(context)

    assert issues == ()


def test_tie_to_a_rest_is_reported_with_remove_tie_fix() -> None:
    context = context_of(_tie_into(quarter_rest("P1-pg1-m2-v1-e1")))

    issues = check_tie_target(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "tie_target:P1-pg1-m1-v1-e4:tie"
    assert only_issue.level == IssueLevel.ELEMENT
    assert only_issue.target_id == TIED_NOTE_ID
    assert only_issue.message == (
        "This note is tied to a rest. A tie only joins notes of the same pitch."
    )
    assert only_issue.suggested_action == SuggestedFix(
        description="Remove the tie", edits=(RemoveTie(element_id=TIED_NOTE_ID),)
    )


def test_tie_to_a_different_pitch_names_both_pitches() -> None:
    other_pitch_note: Note = replace(quarter_note("P1-pg1-m2-v1-e1"), pitch=D_4)
    context = context_of(_tie_into(other_pitch_note))

    issues = check_tie_target(context)

    assert issues[0].message == (
        "This C4 is tied to a D4. A tie only joins notes of the same pitch."
    )


def test_tie_at_the_end_of_the_voice_line_is_reported() -> None:
    context = context_of(score_of(_first_measure_ending_with_tie()))

    issues = check_tie_target(context)

    assert issues[0].message == "This note is tied, but no note follows it in its voice."


def test_tie_over_a_failed_page_is_not_checked() -> None:
    second_measure = _second_measure_starting_with(quarter_rest("P1-pg1-m2-v1-e1"))
    second_measure_on_page_3 = measure_on_page(measure=second_measure, page_number=3)
    score = score_of(_first_measure_ending_with_tie(), second_measure_on_page_3)
    context = context_with_failed_pages(score=score, failed_page_numbers=frozenset({2}))

    issues = check_tie_target(context)

    assert issues == ()


def test_tie_at_the_end_before_a_failed_last_page_is_not_checked() -> None:
    score = score_of(_first_measure_ending_with_tie())
    context = context_with_failed_pages(score=score, failed_page_numbers=frozenset({2}))

    issues = check_tie_target(context)

    assert issues == ()


def test_tie_into_a_measure_without_its_voice_after_a_failed_page_is_not_checked() -> None:
    only_second_voice = Voice(voice_number=2, events=(quarter_note("P1-pg3-m1-v2-e1"),))
    measure_without_voice_1 = replace(full_measure(1), voices=(only_second_voice,))
    measure_on_page_3 = measure_on_page(measure=measure_without_voice_1, page_number=3)
    score = score_of(_first_measure_ending_with_tie(), measure_on_page_3)
    context = context_with_failed_pages(score=score, failed_page_numbers=frozenset({2}))

    issues = check_tie_target(context)

    assert issues == ()


def test_tie_from_a_page_with_a_failed_page_elsewhere_is_still_checked() -> None:
    score = _tie_into(quarter_rest("P1-pg1-m2-v1-e1"))
    context = context_with_failed_pages(score=score, failed_page_numbers=frozenset({5}))

    issues = check_tie_target(context)

    assert len(issues) == 1


def _tie_issue_into(target_pitch: Pitch) -> ReviewIssue:
    target = replace(quarter_note("P1-pg1-m2-v1-e1"), pitch=target_pitch)
    (issue,) = check_tie_target(context_of(_tie_into(target)))
    return issue


def test_a_tie_to_another_line_or_space_is_settled() -> None:
    assert _tie_issue_into(D_4).is_settled


def test_a_tie_to_a_note_with_another_accidental_stays_a_case() -> None:
    c_sharp = Pitch(step=Step.C, alteration=1, octave=4)

    assert not _tie_issue_into(c_sharp).is_settled

from app.domain.review.corrections.automatic.confirmed_doubts import (
    confirmed_doubts_as_settled,
    without_confirmed_doubts,
)
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.issue_id import IssueId, issue_id_for_element
from app.domain.review.model.issues.review_issue import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.score import Score
from tests.support.sample_part_scores import QUARTER, PartNotes, score_of_parts

DOUBTED = ElementId("P1-pg1-m1-v1-e1")


def parts_singing(*steps: str) -> Score:
    """One part per step, each read at its own place."""
    parts = [
        PartNotes(part_id=f"P{number}", name=f"Part {number}", measures=(step,))
        for number, step in enumerate(steps, start=1)
    ]
    return score_of_parts(*parts, separate_places=True)


def doubt(*, fix: SuggestedFix | None = None) -> ReviewIssue:
    return ReviewIssue(
        issue_id=issue_id_for_element(
            check_name="low_confidence", target_id=DOUBTED, finding_key="confidence"
        ),
        check_name="low_confidence",
        level=IssueLevel.ELEMENT,
        target_id=DOUBTED,
        message="Hard to read.",
        suggested_action=fix,
    )


def is_left(*, score: Score, issue: ReviewIssue) -> bool:
    return without_confirmed_doubts(issues=(issue,), score=score) == (issue,)


def test_a_pitch_two_other_parts_have_is_no_longer_doubted() -> None:
    assert not is_left(score=parts_singing("C", "C", "C"), issue=doubt())


def test_one_other_part_is_not_enough() -> None:
    assert is_left(score=parts_singing("C", "C", "E"), issue=doubt())


def test_a_fix_to_another_octave_keeps_the_doubt() -> None:
    reading = NoteReading(pitch=Pitch(step=Step.C, alteration=0, octave=5), duration=QUARTER)
    edit = ReplaceEvent(element_id=DOUBTED, replacement=reading)
    fix = SuggestedFix(description="Change", edits=(edit,))

    assert is_left(score=parts_singing("C", "C", "C"), issue=doubt(fix=fix))


def settled_doubts(
    *, kept: tuple[ReviewIssue, ...] = (), answered: frozenset[IssueId] = frozenset()
) -> tuple[ReviewIssue, ...]:
    """What is listed as settled of the one doubt."""
    return confirmed_doubts_as_settled(
        issues=(doubt(),), kept_issues=kept, answered_issue_ids=answered
    )


def test_a_dropped_doubt_is_still_listed_as_settled() -> None:
    (settled,) = settled_doubts()

    assert settled.is_settled
    assert settled.issue_id == doubt().issue_id
    assert settled.message.startswith("Not asked, because other parts")


def test_a_kept_doubt_is_not_listed_twice() -> None:
    assert settled_doubts(kept=(doubt(),)) == ()


def test_a_doubt_the_ai_answered_is_not_listed_again() -> None:
    assert settled_doubts(answered=frozenset({doubt().issue_id})) == ()

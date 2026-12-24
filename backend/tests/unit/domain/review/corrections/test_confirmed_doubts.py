from app.domain.review.corrections.confirmed_doubts import (
    without_confirmed_doubts,
)
from app.domain.review.model.edits import (
    ReplaceEvent,
)
from app.domain.review.model.issue_id import (
    issue_id_for_element,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
)
from app.domain.score.model.score import (
    Score,
)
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


def fix_to(*, step: Step, duration: Duration = QUARTER) -> SuggestedFix:
    reading = NoteReading(pitch=Pitch(step=step, alteration=0, octave=4), duration=duration)
    return SuggestedFix(
        description="Change", edits=(ReplaceEvent(element_id=DOUBTED, replacement=reading),)
    )


def is_left(*, score: Score, issue: ReviewIssue) -> bool:
    return without_confirmed_doubts(issues=(issue,), score=score) == (issue,)


def test_a_pitch_two_other_parts_have_is_no_longer_doubted() -> None:
    assert not is_left(score=parts_singing("C", "C", "C"), issue=doubt())


def test_one_other_part_is_not_enough() -> None:
    assert is_left(score=parts_singing("C", "C", "E"), issue=doubt())


def test_a_unison_copied_from_one_reading_confirms_nothing() -> None:
    parts = [PartNotes(part_id=f"P{number}", name="Choir", measures=("C",)) for number in (1, 2, 3)]

    assert is_left(score=score_of_parts(*parts), issue=doubt())


def test_a_fix_that_sounds_in_more_places_keeps_the_doubt() -> None:
    score = parts_singing("C", "C", "C", "E", "E", "E")

    assert is_left(score=score, issue=doubt(fix=fix_to(step=Step.E)))
    assert not is_left(score=score, issue=doubt(fix=fix_to(step=Step.D)))


def test_a_fix_of_the_note_value_keeps_the_doubt() -> None:
    fix = fix_to(step=Step.C, duration=Duration(note_value=NoteValue.HALF))

    assert is_left(score=parts_singing("C", "C", "C"), issue=doubt(fix=fix))


def test_a_fix_to_another_octave_keeps_the_doubt() -> None:
    reading = NoteReading(pitch=Pitch(step=Step.C, alteration=0, octave=5), duration=QUARTER)
    edit = ReplaceEvent(element_id=DOUBTED, replacement=reading)
    fix = SuggestedFix(description="Change", edits=(edit,))

    assert is_left(score=parts_singing("C", "C", "C"), issue=doubt(fix=fix))

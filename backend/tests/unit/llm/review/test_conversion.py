from app.domain.review.ai_solving.doubts import (
    doubtful_bars,
)
from app.domain.review.ai_solving.resolutions import (
    Certainty,
    DoubtfulBar,
)
from app.domain.review.model.issues import (
    SuggestedFix,
)
from app.domain.score.basics.pitch import (
    Step,
)
from app.llm.review.bar_text import (
    bar_question_text,
)
from app.llm.review.conversion import (
    verdicts_from_output,
)
from app.llm.review.output_schema import (
    BarReviewOutput,
    DoubtVerdictOutput,
)
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    issue_about,
    two_part_score,
)

FIX = SuggestedFix(description="Make it a D", edits=(change_to_d(),))


def _bar() -> DoubtfulBar:
    (bar,) = doubtful_bars(
        score=two_part_score(),
        issues=(issue_about(SOPRANO_NOTE, fixes=(FIX,)),),
        findings=(),
    )
    return bar


def _answer(**changed: str | int) -> BarReviewOutput:
    """An answer that keeps doubt 1 as read, with the given fields changed."""
    fields: dict[str, str | int | None] = {
        "doubt": 1,
        "choice": "as_read",
        "fix_number": None,
        "pitch": None,
        "certainty": "likely",
    }
    fields.update(changed)
    return BarReviewOutput(verdicts=(DoubtVerdictOutput.model_validate(fields),))


def test_the_question_names_every_note_of_the_bar_and_the_fixes() -> None:
    question = bar_question_text(score=two_part_score(), bar=_bar())

    assert "Soprano: n1=C4 quarter, n2=D4 quarter" in question
    assert "Alto: n5=E4 quarter" in question
    assert "## Bar after\nSoprano: G4 quarter" in question
    assert "1. About n1: Hard to read." in question
    assert "fix 1: Make it a D" in question
    assert "one step off would be D4 or B3" in question


def test_as_read_keeps_the_score() -> None:
    answer = _answer()

    (verdict,) = verdicts_from_output(output=answer, bar=_bar(), score=two_part_score())

    assert verdict.edits == ()
    assert verdict.certainty is Certainty.LIKELY


def test_a_fix_number_takes_the_edits_of_that_fix() -> None:
    answer = _answer(choice="fix", fix_number=1)

    (verdict,) = verdicts_from_output(output=answer, bar=_bar(), score=two_part_score())

    assert verdict.edits == FIX.edits


def test_another_pitch_replaces_the_note() -> None:
    answer = _answer(choice="pitch", pitch="B3")

    (verdict,) = verdicts_from_output(output=answer, bar=_bar(), score=two_part_score())

    (edit,) = verdict.edits
    assert edit.element_id == SOPRANO_NOTE
    assert str(Step.B) in str(edit)


def test_the_same_pitch_again_keeps_the_score() -> None:
    answer = _answer(choice="pitch", pitch="C4")

    (verdict,) = verdicts_from_output(output=answer, bar=_bar(), score=two_part_score())

    assert verdict.edits == ()


def test_answers_that_cannot_be_used_count_as_not_judged() -> None:
    unusable = [
        _answer(choice="fix", fix_number=2),
        _answer(choice="pitch"),
        _answer(doubt=9),
    ]

    verdicts = [
        verdicts_from_output(output=answer, bar=_bar(), score=two_part_score())
        for answer in unusable
    ]

    assert verdicts == [(), (), ()]

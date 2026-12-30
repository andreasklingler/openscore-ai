from app.domain.review.ai_solving.resolutions import Certainty, Resolution, Verdict
from app.domain.review.ai_solving.second_round import (
    RoundResults,
    resolutions_after_second_round,
    second_round,
)
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.score.model.score import Score
from tests.support.sample_part_scores import PartNotes, score_of_parts
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    change_to_e,
    harmony_verdict,
    issue_about,
)


def _c_major_chords() -> Score:
    return score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CCCC",)),
        PartNotes(part_id="P2", name="Alto", measures=("EEEE",)),
        PartNotes(part_id="P3", name="Bass", measures=("CCCC",)),
    )


def _settled(edit: ScoreEdit, *, is_left_to_user: bool = False) -> Resolution:
    """What the first round made of an issue about the edit's note."""
    return Resolution(
        element_id=edit.element_id,
        issue_id=issue_about(edit.element_id).issue_id,
        edits=(edit,),
        certainty=Certainty.LIKELY,
        is_left_to_user=is_left_to_user,
    )


def _after_both(
    *, first: tuple[Resolution, ...], second: tuple[Verdict, ...]
) -> tuple[Resolution, ...]:
    score = _c_major_chords()
    results = RoundResults(
        score_as_read=score,
        score_after_first=second_round(score=score, resolutions=first).score,
        first=first,
        second=second,
    )
    return resolutions_after_second_round(results)


def _sure(edit: ScoreEdit) -> Verdict:
    return harmony_verdict(edit.element_id, certainty=Certainty.SURE, edits=(edit,))


def test_a_change_that_clashes_is_asked_about_again_on_the_changed_score() -> None:
    again = second_round(score=_c_major_chords(), resolutions=(_settled(change_to_d()),))

    assert SOPRANO_NOTE in [doubt.element_id for bar in again.bars for doubt in bar.doubts]
    assert again.score != _c_major_chords()


def test_without_a_change_nothing_is_asked_again() -> None:
    assert second_round(score=_c_major_chords(), resolutions=()).bars == ()


def test_a_sure_second_answer_replaces_a_change_that_was_made() -> None:
    first = _settled(change_to_d())

    (revised,) = _after_both(first=(first,), second=(_sure(change_to_e()),))

    assert (revised.issue_id, revised.edits) == (first.issue_id, (change_to_e(),))


def test_a_second_answer_that_is_not_sure_counts_for_nothing() -> None:
    first = (_settled(change_to_d()),)
    second = harmony_verdict(SOPRANO_NOTE, certainty=Certainty.LIKELY, edits=(change_to_e(),))

    assert _after_both(first=first, second=(second,)) == first

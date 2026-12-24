from app.domain.review.ai_solving.applying import (
    UserChanges,
    apply_ai_resolutions,
)
from app.domain.review.ai_solving.resolutions import (
    Certainty,
    Resolution,
    Verdict,
)
from app.domain.review.ai_solving.second_round import (
    RoundResults,
    resolutions_after_second_round,
    second_round,
)
from app.domain.review.model.edits import (
    RemoveTie,
    ReplaceEvent,
    ScoreEdit,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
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
from tests.unit.domain.review.ai_solving.builders import (
    ALTO_NOTE,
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


def _reading_of(*, element_id: ElementId, step: Step) -> ReplaceEvent:
    pitch = Pitch(step=step, alteration=0, octave=4)
    reading = NoteReading(pitch=pitch, duration=QUARTER)
    return ReplaceEvent(element_id=element_id, replacement=reading)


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


def test_a_second_answer_back_to_what_was_read_leaves_no_change() -> None:
    back = _reading_of(element_id=SOPRANO_NOTE, step=Step.C)

    (revised,) = _after_both(first=(_settled(change_to_d()),), second=(_sure(back),))

    assert (revised.edits, revised.certainty) == ((), Certainty.SURE)


def test_an_open_suggestion_about_a_note_stays_and_nothing_is_added() -> None:
    open_suggestion = _settled(change_to_d(), is_left_to_user=True)

    resolutions = _after_both(first=(open_suggestion,), second=(_sure(change_to_e()),))

    assert resolutions == (open_suggestion,)


def test_an_open_suggestion_beside_a_made_change_stays_as_it_is() -> None:
    made = _settled(change_to_d())
    open_change = _reading_of(element_id=SOPRANO_NOTE, step=Step.A)
    open_suggestion = _settled(open_change, is_left_to_user=True)

    revised, unchanged = _after_both(first=(made, open_suggestion), second=(_sure(change_to_e()),))

    assert (revised.edits, unchanged) == ((change_to_e(),), open_suggestion)


def test_a_removed_tie_counts_as_a_change_that_was_made() -> None:
    first = _settled(RemoveTie(element_id=SOPRANO_NOTE))

    (revised,) = _after_both(first=(first,), second=(_sure(change_to_e()),))

    assert revised.edits == (change_to_e(),)


def test_a_note_first_changed_in_the_second_round_gets_its_own_resolution() -> None:
    first = _settled(change_to_d())

    revised, added = _after_both(first=(first,), second=(_sure(change_to_d(ALTO_NOTE)),))

    assert (revised, added.element_id, added.issue_id) == (first, ALTO_NOTE, None)


def test_a_note_brought_back_stays_back_although_another_change_of_it_was_not_made() -> None:
    made = _settled(change_to_d())
    other = _settled(_reading_of(element_id=SOPRANO_NOTE, step=Step.A))
    back = _reading_of(element_id=SOPRANO_NOTE, step=Step.C)

    resolutions = _after_both(first=(made, other), second=(_sure(back),))

    corrections = apply_ai_resolutions(
        score=_c_major_chords(), resolutions=resolutions, user_changes=UserChanges()
    )
    assert corrections.score == _c_major_chords()
    assert resolutions[1].is_left_to_user


def test_a_sure_answer_about_another_note_of_a_chord_keeps_the_first_change() -> None:
    first = _settled(change_to_d())
    other_note = _reading_of(element_id=element_id_from_text(f"{SOPRANO_NOTE}-n2"), step=Step.D)

    resolutions = _after_both(first=(first,), second=(_sure(other_note),))

    assert resolutions[0] == first

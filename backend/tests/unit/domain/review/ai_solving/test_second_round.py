from app.domain.review.ai_solving.choosing import resolutions_from_sheet_verdicts
from app.domain.review.ai_solving.resolutions import Certainty, Resolution, Verdict
from app.domain.review.ai_solving.second_round import (
    RoundAnswers,
    second_round,
    verdicts_of_both_rounds,
)
from app.domain.review.edits import ReplaceEvent, ScoreEdit
from app.domain.score.element_id import ElementId
from app.domain.score.pitch import Pitch, Step
from app.domain.score.provenance import NoteReading
from app.domain.score.score import Score
from tests.sample_part_scores import QUARTER, PartNotes, score_of_parts
from tests.unit.domain.review.ai_solving.builders import (
    ALTO_NOTE,
    SOPRANO_NOTE,
    change_to_d,
    change_to_e,
    harmony_verdict,
    verdict,
)


def _c_major_chords() -> Score:
    return score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CCCC",)),
        PartNotes(part_id="P2", name="Alto", measures=("EEEE",)),
        PartNotes(part_id="P3", name="Bass", measures=("CCCC",)),
    )


def _merged(*, first: Verdict, second: Verdict) -> tuple[Verdict, ...]:
    score = _c_major_chords()
    after_first = second_round(
        score=score, resolutions=tuple(_change_of(edit) for edit in first.edits)
    ).score
    answers = RoundAnswers(
        score_as_read=score, score_after_first=after_first, first=(first,), second=(second,)
    )
    return verdicts_of_both_rounds(answers)


def _change_of(edit: ScoreEdit) -> Resolution:
    assert isinstance(edit, ReplaceEvent)
    return _change(edit)


def _change(edit: ReplaceEvent) -> Resolution:
    return Resolution(
        element_id=edit.element_id, issue_id=None, edits=(edit,), certainty=Certainty.SURE
    )


def test_a_change_that_clashes_is_asked_about_again_on_the_changed_score() -> None:
    again = second_round(score=_c_major_chords(), resolutions=(_change(change_to_d()),))

    assert SOPRANO_NOTE in [doubt.element_id for bar in again.bars for doubt in bar.doubts]
    assert again.score != _c_major_chords()


def test_without_a_change_nothing_is_asked_again() -> None:
    assert second_round(score=_c_major_chords(), resolutions=()).bars == ()


def test_a_sure_second_answer_replaces_the_first_change() -> None:
    first = verdict(SOPRANO_NOTE, certainty=Certainty.LIKELY, edits=(change_to_d(),))
    second = harmony_verdict(SOPRANO_NOTE, certainty=Certainty.SURE, edits=(change_to_e(),))

    (revised,) = _merged(first=first, second=second)

    assert (revised.doubt, revised.edits) == (first.doubt, second.edits)


def test_an_unsure_second_answer_leaves_the_first_one() -> None:
    first = verdict(SOPRANO_NOTE, certainty=Certainty.SURE, edits=(change_to_d(),))
    second = harmony_verdict(SOPRANO_NOTE, certainty=Certainty.LIKELY, edits=(change_to_e(),))

    assert _merged(first=first, second=second) == (first,)


def test_a_note_first_asked_about_in_the_second_round_is_added() -> None:
    first = verdict(SOPRANO_NOTE, certainty=Certainty.SURE)
    second = harmony_verdict(ALTO_NOTE, certainty=Certainty.SURE, edits=(change_to_d(ALTO_NOTE),))

    assert _merged(first=first, second=second) == (first, second)


def test_a_part_sheet_check_changes_a_newly_doubted_note_only_when_sure() -> None:
    answers: tuple[Verdict, ...] = (
        harmony_verdict(SOPRANO_NOTE, certainty=Certainty.LIKELY, edits=(change_to_d(),)),
        harmony_verdict(ALTO_NOTE, certainty=Certainty.SURE, edits=(change_to_d(ALTO_NOTE),)),
    )

    resolutions = resolutions_from_sheet_verdicts(verdicts=answers, sheet_source_number=2)

    assert [resolution.element_id for resolution in resolutions] == [ALTO_NOTE]


def test_a_second_answer_back_to_what_was_read_leaves_no_change() -> None:
    first = verdict(SOPRANO_NOTE, certainty=Certainty.SURE, edits=(change_to_d(),))
    back = _reading_of(element_id=SOPRANO_NOTE, step=Step.C)
    second = harmony_verdict(SOPRANO_NOTE, certainty=Certainty.SURE, edits=(back,))

    (revised,) = _merged(first=first, second=second)

    assert (revised.edits, revised.certainty) == ((), Certainty.SURE)


def test_a_second_answer_keeps_the_first_ones_changes_of_other_notes() -> None:
    first = verdict(
        SOPRANO_NOTE, certainty=Certainty.SURE, edits=(change_to_d(), change_to_d(ALTO_NOTE))
    )
    alto_to_g = _reading_of(element_id=ALTO_NOTE, step=Step.G)
    second = harmony_verdict(ALTO_NOTE, certainty=Certainty.SURE, edits=(alto_to_g,))

    (revised,) = _merged(first=first, second=second)

    assert revised.edits == (change_to_d(), alto_to_g)


def _reading_of(*, element_id: ElementId, step: Step) -> ReplaceEvent:
    pitch = Pitch(step=step, alteration=0, octave=4)
    reading = NoteReading(pitch=pitch, duration=QUARTER)
    return ReplaceEvent(element_id=element_id, replacement=reading)


def test_a_change_that_was_not_made_is_not_replaced_by_the_second_round() -> None:
    bar_fix = _reading_of(element_id=SOPRANO_NOTE, step=Step.A)
    about_the_bar = verdict("P1-pg1-m1", certainty=Certainty.UNSURE, edits=(bar_fix,))
    second = harmony_verdict(SOPRANO_NOTE, certainty=Certainty.SURE, edits=(change_to_d(),))
    score = _c_major_chords()
    answers = RoundAnswers(
        score_as_read=score, score_after_first=score, first=(about_the_bar,), second=(second,)
    )

    assert verdicts_of_both_rounds(answers) == (about_the_bar, second)


def test_an_open_suggestion_about_the_same_note_stays_as_it_is() -> None:
    made = verdict(SOPRANO_NOTE, certainty=Certainty.SURE, edits=(change_to_d(),))
    open_change = _reading_of(element_id=SOPRANO_NOTE, step=Step.A)
    open_suggestion = verdict(SOPRANO_NOTE, certainty=Certainty.UNSURE, edits=(open_change,))
    second = harmony_verdict(SOPRANO_NOTE, certainty=Certainty.SURE, edits=(change_to_e(),))
    score = _c_major_chords()
    after_first = second_round(score=score, resolutions=(_change(change_to_d()),)).score
    answers = RoundAnswers(
        score_as_read=score,
        score_after_first=after_first,
        first=(made, open_suggestion),
        second=(second,),
    )

    revised, unchanged = verdicts_of_both_rounds(answers)

    assert (revised.edits, unchanged) == ((change_to_e(),), open_suggestion)

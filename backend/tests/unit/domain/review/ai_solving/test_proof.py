from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.proof import AI_SUGGESTION_CHECK_NAME
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.model.corrected_score import AutomaticCorrections
from app.domain.review.model.edits import ReplaceEvent
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.events import Note
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    change_to_e,
    two_part_score,
)

ALTO_FIRST_NOTE = element_id_from_text("P2-pg1-m1-v1-e1")


def _harmony_change(
    edit: ReplaceEvent, *, certainty: Certainty = Certainty.SURE, sheet: int | None = None
) -> Resolution:
    """A change of the soprano's first C; the alto sings an E at that moment."""
    return Resolution(
        element_id=SOPRANO_NOTE,
        issue_id=None,
        edits=(edit,),
        certainty=certainty,
        sheet_source_number=sheet,
    )


def _applied(
    *resolutions: Resolution, user_changes: UserChanges | None = None
) -> AutomaticCorrections:
    return apply_ai_resolutions(
        score=two_part_score(),
        resolutions=resolutions,
        user_changes=user_changes or UserChanges(),
    )


def _first_soprano_pitch(corrections: AutomaticCorrections) -> Pitch:
    event = corrections.score.parts[0].measures[0].voices[0].events[0]
    assert isinstance(event, Note)
    return event.pitch


def _is_offered_as_a_case(corrections: AutomaticCorrections) -> bool:
    (entry,) = corrections.issues
    is_unchanged = _first_soprano_pitch(corrections).step is Step.C
    is_suggestion = entry.check_name == AI_SUGGESTION_CHECK_NAME
    return is_unchanged and is_suggestion and not entry.is_handled_automatically


def test_a_sure_change_to_a_pitch_another_part_sounds_is_made() -> None:
    corrections = _applied(_harmony_change(change_to_e()))

    assert _first_soprano_pitch(corrections).step is Step.E


def test_a_change_no_other_part_confirms_is_a_case() -> None:
    corrections = _applied(_harmony_change(change_to_d()))

    assert _is_offered_as_a_case(corrections)
    assert corrections.issues[0].offered_fixes()[0].edits == (change_to_d(),)


def test_a_change_the_ai_only_thinks_likely_is_a_case() -> None:
    corrections = _applied(_harmony_change(change_to_e(), certainty=Certainty.LIKELY))

    assert _is_offered_as_a_case(corrections)


def test_a_part_with_the_read_pitch_does_not_confirm_another_octave_of_it() -> None:
    octave_up = NoteReading(pitch=Pitch(step=Step.E, alteration=0, octave=5), duration=QUARTER)
    to_the_octave_above = ReplaceEvent(element_id=SOPRANO_NOTE, replacement=octave_up)
    read_as_e = _applied(_harmony_change(change_to_e())).score

    corrections = apply_ai_resolutions(
        score=read_as_e,
        resolutions=(_harmony_change(to_the_octave_above),),
        user_changes=UserChanges(),
    )

    assert _first_soprano_pitch(corrections).octave == 4


def test_a_second_round_answer_after_a_part_sheet_check_needs_proof_too() -> None:
    corrections = _applied(_harmony_change(change_to_d(), sheet=1))

    assert _is_offered_as_a_case(corrections)


def test_a_note_gets_one_suggestion_and_no_later_change() -> None:
    corrections = _applied(_harmony_change(change_to_d()), _harmony_change(change_to_e()))

    assert _is_offered_as_a_case(corrections)


def test_a_note_the_user_put_in_is_no_proof() -> None:
    edited = UserChanges(edited_element_ids=frozenset({ALTO_FIRST_NOTE}))

    corrections = _applied(_harmony_change(change_to_e()), user_changes=edited)

    assert _is_offered_as_a_case(corrections)


def test_another_part_cannot_prove_a_jump_beyond_a_third() -> None:
    far_e = NoteReading(pitch=Pitch(step=Step.E, alteration=0, octave=5), duration=QUARTER)
    jump = ReplaceEvent(element_id=SOPRANO_NOTE, replacement=far_e)

    corrections = _applied(_harmony_change(jump))

    assert _is_offered_as_a_case(corrections)

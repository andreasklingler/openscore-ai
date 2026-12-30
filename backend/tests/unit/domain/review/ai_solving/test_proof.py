from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.proof import AI_SUGGESTION_CHECK_NAME
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.model.corrected_score import AutomaticCorrections
from app.domain.score.basics.pitch import Step
from app.domain.score.model.events import Note
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    change_to_e,
    two_part_score,
)


def _harmony_change(*, step: Step, certainty: Certainty) -> AutomaticCorrections:
    """The soprano's first C is changed; the alto sings an E at that moment."""
    edit = change_to_e() if step is Step.E else change_to_d()
    resolution = Resolution(
        element_id=SOPRANO_NOTE, issue_id=None, edits=(edit,), certainty=certainty
    )
    return apply_ai_resolutions(
        score=two_part_score(), resolutions=(resolution,), user_changes=UserChanges()
    )


def _first_soprano_step(corrections: AutomaticCorrections) -> Step:
    event = corrections.score.parts[0].measures[0].voices[0].events[0]
    assert isinstance(event, Note)
    return event.pitch.step


def test_a_sure_change_to_a_pitch_another_part_sounds_is_made() -> None:
    corrections = _harmony_change(step=Step.E, certainty=Certainty.SURE)

    assert _first_soprano_step(corrections) is Step.E


def test_a_change_no_other_part_confirms_is_a_case() -> None:
    corrections = _harmony_change(step=Step.D, certainty=Certainty.SURE)

    (case,) = corrections.issues
    assert _first_soprano_step(corrections) is Step.C
    assert case.check_name == AI_SUGGESTION_CHECK_NAME
    assert not case.is_handled_automatically
    assert case.offered_fixes()[0].edits == (change_to_d(),)


def test_a_change_the_ai_only_thinks_likely_is_a_case() -> None:
    corrections = _harmony_change(step=Step.E, certainty=Certainty.LIKELY)

    assert _first_soprano_step(corrections) is Step.C
    assert corrections.issues[0].check_name == AI_SUGGESTION_CHECK_NAME

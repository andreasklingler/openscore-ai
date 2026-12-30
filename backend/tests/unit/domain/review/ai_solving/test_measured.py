from dataclasses import replace

from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.doubts import can_be_judged
from app.domain.review.ai_solving.measured import PageEvidence, resolutions_checked_against_page
from app.domain.review.ai_solving.proof import HarmonyProof
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.comparisons.twin_check import TWIN_PASSAGE_CHECK_NAME
from app.domain.review.model.edits import ReplaceEvent, ScoreEdit
from app.domain.review.model.issue_id import issue_id_for_element
from app.domain.review.model.issues import SuggestedFix
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    change_to_e,
    issue_about,
    two_part_score,
)


def _checked(
    *, measured: ReplaceEvent | None, edits: tuple[ScoreEdit, ...] = (), sheet: int | None = None
) -> Resolution:
    """The AI's sure answer about the soprano's first C; the alto sings an E at that moment."""
    resolution = Resolution(
        element_id=SOPRANO_NOTE,
        issue_id=issue_about(SOPRANO_NOTE).issue_id,
        edits=edits,
        certainty=Certainty.SURE,
        sheet_source_number=sheet,
    )
    issues = ()
    if measured is not None:
        fix = SuggestedFix(description="Change", edits=(measured,))
        issues = (issue_about(SOPRANO_NOTE, fixes=(fix,)),)
    read_c = NoteReading(pitch=Pitch(step=Step.C, alteration=0, octave=4), duration=QUARTER)
    evidence = PageEvidence(
        issues=issues,
        read_notes={SOPRANO_NOTE: read_c},
        other_parts=HarmonyProof(
            score=two_part_score(), edited_element_ids=frozenset(), locked_voice_ids=frozenset()
        ),
    )
    (checked,) = resolutions_checked_against_page(resolutions=(resolution,), evidence=evidence)
    return checked


def test_the_measured_pitch_another_part_sings_wins_over_the_ai() -> None:
    checked = _checked(measured=change_to_e())

    corrections = apply_ai_resolutions(
        score=two_part_score(), resolutions=(checked,), user_changes=UserChanges()
    )

    assert checked.edits == (change_to_e(),)
    assert corrections.measured_element_ids == {SOPRANO_NOTE}


def test_a_measured_pitch_no_other_part_sings_changes_nothing() -> None:
    checked = _checked(measured=change_to_d())

    assert checked.edits == ()
    assert not checked.is_measured


def test_a_sheet_change_the_page_does_not_confirm_is_left_to_the_user() -> None:
    checked = _checked(measured=None, edits=(change_to_d(),), sheet=1)

    assert checked.is_left_to_user


def test_a_sheet_change_the_page_measures_the_same_stays_silent() -> None:
    checked = _checked(measured=change_to_d(), edits=(change_to_d(),), sheet=1)

    assert not checked.is_left_to_user


def test_a_twin_passage_doubt_is_not_put_to_the_ai() -> None:
    issue = replace(
        issue_about(SOPRANO_NOTE),
        check_name=TWIN_PASSAGE_CHECK_NAME,
        issue_id=issue_id_for_element(
            check_name=TWIN_PASSAGE_CHECK_NAME, target_id=SOPRANO_NOTE, finding_key="twin"
        ),
    )

    assert not can_be_judged(issue)

from app.domain.review.ai_solving.applying import (
    UserChanges,
    apply_ai_resolutions,
    resolved_issues,
)
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.automatic_corrections import apply_automatic_corrections
from app.domain.review.edits import KeepAsRead, ScoreEdit
from app.domain.review.issues import SuggestedFix
from app.domain.score.events import Note
from app.domain.score.pitch import Step
from app.domain.score.score import Score
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    issue_about,
    two_part_score,
)


def _resolution(
    *,
    edits: tuple[ScoreEdit, ...],
    certainty: Certainty = Certainty.SURE,
    is_left_to_user: bool = False,
) -> Resolution:
    return Resolution(
        element_id=SOPRANO_NOTE,
        issue_id=issue_about(SOPRANO_NOTE).issue_id,
        edits=edits,
        certainty=certainty,
        is_left_to_user=is_left_to_user,
    )


def _first_step(score: Score) -> Step:
    event = score.parts[0].measures[0].voices[0].events[0]
    assert isinstance(event, Note)
    return event.pitch.step


def test_a_change_is_applied_with_an_entry_that_undoes_it() -> None:
    corrections = apply_automatic_corrections(
        score=two_part_score(),
        decisions=(),
        resolutions=(_resolution(edits=(change_to_d(),), certainty=Certainty.UNSURE),),
    )

    (entry,) = corrections.issues
    assert _first_step(corrections.score) is Step.D
    assert entry.is_pre_corrected
    assert entry.is_unsure
    assert entry.message.startswith("Unsure: ")
    assert entry.undo_fix_index() == 0
    assert entry.offered_fixes()[0].edits == (KeepAsRead(element_id=SOPRANO_NOTE),)


def test_an_undone_change_is_left_out() -> None:
    resolutions = (_resolution(edits=(change_to_d(),)),)
    applied = apply_ai_resolutions(
        score=two_part_score(), resolutions=resolutions, user_changes=UserChanges()
    )
    undone = UserChanges(undone_issue_ids=frozenset({applied.issues[0].issue_id}))

    corrections = apply_ai_resolutions(
        score=two_part_score(), resolutions=resolutions, user_changes=undone
    )

    assert _first_step(corrections.score) is Step.C
    assert corrections.issues == ()


def test_a_note_the_user_changed_stays_as_they_left_it() -> None:
    edited = UserChanges(edited_element_ids=frozenset({SOPRANO_NOTE}))

    corrections = apply_ai_resolutions(
        score=two_part_score(),
        resolutions=(_resolution(edits=(change_to_d(),)),),
        user_changes=edited,
    )

    assert _first_step(corrections.score) is Step.C


def test_an_issue_kept_as_read_is_settled_and_still_offers_its_fixes() -> None:
    fix = SuggestedFix(description="Make it a D", edits=(change_to_d(),))

    (issue,) = resolved_issues(
        issues=(issue_about(SOPRANO_NOTE, fixes=(fix,)),),
        resolutions=(_resolution(edits=(), certainty=Certainty.UNSURE),),
    )

    assert issue.is_settled
    assert issue.is_unsure
    assert issue.offered_fixes() == (fix,)


def test_an_issue_left_to_the_user_suggests_the_ai_change_first() -> None:
    (issue,) = resolved_issues(
        issues=(issue_about(SOPRANO_NOTE),),
        resolutions=(_resolution(edits=(change_to_d(),), is_left_to_user=True),),
    )

    assert not issue.is_handled_automatically
    assert issue.offered_fixes()[0].edits == (change_to_d(),)


def test_an_issue_whose_change_was_applied_is_dropped() -> None:
    issues = resolved_issues(
        issues=(issue_about(SOPRANO_NOTE),),
        resolutions=(_resolution(edits=(change_to_d(),)),),
    )

    assert issues == ()

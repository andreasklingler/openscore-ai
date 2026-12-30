from dataclasses import replace
from uuid import uuid4

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions, resolved_issues
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.model.edits.note_edit_types import KeepAsRead, ReplaceEvent
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.edits.sign_edit_types import SetDynamic
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.issues.review_issue import SuggestedFix
from app.domain.review.model.records.corrected_score import AutomaticCorrections
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import measure_and_voice_of, voice_id_of_element
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.basics.signatures import TimeSignature
from app.domain.score.marks.directions import DirectionPlace, Dynamic
from app.domain.score.model.events import Note
from app.domain.score.model.score import Score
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
        corrections=AutomaticCorrections(score=two_part_score(), issues=()),
    )

    assert issue.is_settled
    assert issue.message.startswith("Unsure: ")
    assert issue.offered_fixes() == (fix,)


def test_an_issue_left_to_the_user_suggests_the_ai_change_first() -> None:
    (issue,) = resolved_issues(
        issues=(issue_about(SOPRANO_NOTE),),
        resolutions=(_resolution(edits=(change_to_d(),), is_left_to_user=True),),
        corrections=AutomaticCorrections(score=two_part_score(), issues=()),
    )

    assert not issue.is_handled_automatically
    assert issue.offered_fixes()[0].edits == (change_to_d(),)


def _note_with_length(*, step: Step, duration: Duration) -> ReplaceEvent:
    reading = NoteReading(pitch=Pitch(step=step, alteration=0, octave=4), duration=duration)
    return ReplaceEvent(element_id=SOPRANO_NOTE, replacement=reading)


def _score_in_four_four() -> Score:
    score = two_part_score()
    signature = TimeSignature(beats=4, beat_unit=4)
    parts = tuple(
        replace(
            part,
            measures=(
                replace(part.measures[0], printed_time_signature=signature),
                *part.measures[1:],
            ),
        )
        for part in score.parts
    )
    return replace(score, parts=parts)


def test_a_change_that_would_overfill_a_bar_is_not_made() -> None:
    too_long = _note_with_length(step=Step.D, duration=Duration(note_value=NoteValue.HALF))
    resolution = _resolution(edits=(too_long,))

    corrections = apply_ai_resolutions(
        score=_score_in_four_four(), resolutions=(resolution,), user_changes=UserChanges()
    )

    assert corrections.score == _score_in_four_four()
    assert corrections.issues == ()
    assert resolution.issue_id not in corrections.handled_issue_ids


def test_a_bar_the_user_corrected_is_locked_against_the_ai() -> None:
    locked = UserChanges(locked_voice_ids=frozenset({voice_id_of_element(SOPRANO_NOTE)}))

    corrections = apply_ai_resolutions(
        score=two_part_score(),
        resolutions=(_resolution(edits=(change_to_d(),)),),
        user_changes=locked,
    )

    assert _first_step(corrections.score) is Step.C


def test_a_dynamic_on_a_note_does_not_stop_the_ai_from_changing_it() -> None:
    dynamic = SetDynamic(
        element_id=SOPRANO_NOTE,
        measure_id=measure_and_voice_of(voice_id_of_element(SOPRANO_NOTE))[0],
        place=DirectionPlace(),
        dynamic=Dynamic.P,
    )
    decision = RecordedDecision(
        job_id=JobId(uuid4()),
        issue_id=IssueId("user_correction:dynamic"),
        kind=DecisionKind.ACCEPT,
        seen_score_version=ScoreVersion(1),
        produced_score_version=ScoreVersion(2),
        accepted_edits=(dynamic,),
    )

    corrections = apply_automatic_corrections(
        score=two_part_score(),
        decisions=(decision,),
        resolutions=(_resolution(edits=(change_to_d(),)),),
    )

    assert _first_step(corrections.score) is Step.D

from dataclasses import replace

from app.domain.review.ai_solving.applying import (
    UserChanges,
    apply_ai_resolutions,
    resolved_issues,
)
from app.domain.review.ai_solving.resolutions import (
    Certainty,
    Resolution,
)
from app.domain.review.corrections.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.model.corrected_score import (
    AutomaticCorrections,
)
from app.domain.review.model.edits import (
    KeepAsRead,
    ReplaceEvent,
    ScoreEdit,
)
from app.domain.review.model.issues import (
    SuggestedFix,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
)
from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.model.events import (
    Note,
)
from app.domain.score.model.score import (
    Score,
)
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    change_to_e,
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


def test_an_issue_whose_change_was_applied_is_dropped() -> None:
    resolutions = (_resolution(edits=(change_to_d(),)),)
    applied = apply_ai_resolutions(
        score=two_part_score(), resolutions=resolutions, user_changes=UserChanges()
    )

    issues = resolved_issues(
        issues=(issue_about(SOPRANO_NOTE),),
        resolutions=resolutions,
        corrections=applied,
    )

    assert issues == ()


def test_an_issue_whose_change_could_not_be_applied_stays_a_case() -> None:
    resolutions = (_resolution(edits=(change_to_d(),)),)
    edited = UserChanges(edited_element_ids=frozenset({SOPRANO_NOTE}))
    applied = apply_ai_resolutions(
        score=two_part_score(), resolutions=resolutions, user_changes=edited
    )

    issues = resolved_issues(
        issues=(issue_about(SOPRANO_NOTE),),
        resolutions=resolutions,
        corrections=applied,
    )

    assert issues == (issue_about(SOPRANO_NOTE),)


def test_undoing_a_change_does_not_let_another_change_of_the_note_in() -> None:
    first = _resolution(edits=(change_to_d(),))
    second = replace(first, issue_id=None, edits=(change_to_e(),))
    applied = apply_ai_resolutions(
        score=two_part_score(), resolutions=(first, second), user_changes=UserChanges()
    )
    undone = UserChanges(undone_issue_ids=frozenset({applied.issues[0].issue_id}))

    corrections = apply_ai_resolutions(
        score=two_part_score(), resolutions=(first, second), user_changes=undone
    )

    assert len(applied.issues) == 1
    assert _first_step(corrections.score) is Step.C


def test_a_suggestion_for_a_note_the_user_changed_is_no_longer_offered() -> None:
    resolutions = (_resolution(edits=(change_to_d(),), is_left_to_user=True),)
    edited = UserChanges(edited_element_ids=frozenset({SOPRANO_NOTE}))
    applied = apply_ai_resolutions(
        score=two_part_score(), resolutions=resolutions, user_changes=edited
    )

    issues = resolved_issues(
        issues=(issue_about(SOPRANO_NOTE),), resolutions=resolutions, corrections=applied
    )

    assert issues == (issue_about(SOPRANO_NOTE),)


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


def test_another_change_of_the_note_that_fits_the_bar_is_made_instead() -> None:
    too_long = _note_with_length(step=Step.D, duration=Duration(note_value=NoteValue.HALF))

    corrections = apply_ai_resolutions(
        score=_score_in_four_four(),
        resolutions=(_resolution(edits=(too_long,)), _resolution(edits=(change_to_e(),))),
        user_changes=UserChanges(),
    )

    assert _first_step(corrections.score) is Step.E


def test_a_short_bar_is_not_made_too_long() -> None:
    score = _score_in_four_four()
    soprano, alto = score.parts
    first_bar = soprano.measures[0]
    (voice,) = first_bar.voices
    short_bar = replace(first_bar, voices=(replace(voice, events=voice.events[:3]),))
    short_soprano = replace(soprano, measures=(short_bar, *soprano.measures[1:]))
    short_score = replace(score, parts=(short_soprano, alto))
    half = _note_with_length(step=Step.D, duration=Duration(note_value=NoteValue.HALF, dots=1))

    corrections = apply_ai_resolutions(
        score=short_score, resolutions=(_resolution(edits=(half,)),), user_changes=UserChanges()
    )

    assert corrections.score == short_score

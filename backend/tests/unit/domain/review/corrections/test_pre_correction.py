from dataclasses import replace
from uuid import uuid4

from app.domain.jobs.job import (
    JobId,
)
from app.domain.jobs.score_versions import (
    ScoreVersion,
)
from app.domain.review.corrections.pre_correction import (
    pre_correct_bars,
    replay_keeping_decided_bars,
    unconfirmed_corrected_element_ids,
)
from app.domain.review.handling.apply_fix import (
    apply_score_edit,
    apply_suggested_fix,
)
from app.domain.review.model.decisions import (
    DecisionKind,
)
from app.domain.review.model.edits import (
    AppendRest,
    ReplaceEvent,
    ScoreEdit,
)
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.issues import (
    ReviewIssue,
)
from app.domain.review.model.recorded_decisions import (
    RecordedDecision,
)
from app.domain.review.rule_checks.rhythm.measure_duration import (
    check_measure_duration,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
)
from app.domain.score.model.events import (
    Event,
    Note,
    Rest,
)
from app.domain.score.model.score import (
    Score,
)
from app.storage.formats.stored_score import (
    stored_score_from_json,
)
from app.storage.formats.stored_score_conversion import (
    score_from_stored_score,
    stored_score_from_score,
)
from tests.support.sample_scores import score_with_a_short_middle_measure
from tests.unit.domain.review.rule_checks.score_builders import context_of, full_measure, score_of

D_4 = Pitch(step=Step.D, alteration=0, octave=4)


def _second_bar_notes(score: Score) -> list[Note]:
    events = score.parts[0].measures[1].voices[0].events
    return [event for event in events if isinstance(event, Note)]


def _corrected_issue(score: Score) -> ReviewIssue:
    (issue,) = check_measure_duration(context_of(score))
    return issue


def test_a_short_bar_is_corrected_and_keeps_what_was_read() -> None:
    read_score = score_with_a_short_middle_measure()

    pre_correction = pre_correct_bars(read_score)

    voice = pre_correction.score.parts[0].measures[1].voices[0]
    assert pre_correction.corrected_voice_count == 1
    assert voice.events_as_read == read_score.parts[0].measures[1].voices[0].events
    assert _second_bar_notes(pre_correction.score)[0].duration.note_value == NoteValue.HALF


def test_the_corrected_note_is_not_marked_as_confirmed_by_the_user() -> None:
    read_score = score_with_a_short_middle_measure()

    corrected_score = pre_correct_bars(read_score).score

    assert _second_bar_notes(corrected_score)[0].provenance == (
        _second_bar_notes(read_score)[0].provenance
    )


def test_a_score_that_adds_up_is_left_as_it_is() -> None:
    score = score_of(full_measure(0), full_measure(1))

    pre_correction = pre_correct_bars(score)

    assert pre_correction.score == score
    assert pre_correction.corrected_voice_count == 0


def test_the_corrected_bar_is_flagged_with_the_other_choices() -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score

    issue = _corrected_issue(corrected_score)

    assert issue.is_pre_corrected
    assert issue.message == (
        "Corrected automatically: Make the C4 quarter at position 1 a half. Voice 1 was read "
        "with 3 beats, but the 4/4 time signature needs 4."
    )
    assert [fix.description for fix in issue.offered_fixes()][-1] == "Restore what was read"
    assert len(issue.offered_fixes()) == 3


def test_every_choice_of_a_corrected_bar_applies() -> None:
    read_score = score_with_a_short_middle_measure()
    corrected_score = pre_correct_bars(read_score).score

    fixes = _corrected_issue(corrected_score).offered_fixes()
    fixed_scores = [apply_suggested_fix(score=corrected_score, fix=fix) for fix in fixes]

    assert len(_second_bar_notes(fixed_scores[-1])) == 3
    assert fixed_scores[-1].parts[0].measures[1].voices[0].events_as_read is None
    assert check_measure_duration(context_of(fixed_scores[0])) == ()


def test_a_corrected_score_survives_storing() -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score
    json_text = stored_score_from_score(corrected_score).model_dump_json()

    read_back = score_from_stored_score(stored_score_from_json(json_text))

    assert read_back == corrected_score


def _decision(*, issue_id: str, edits: tuple[ScoreEdit, ...]) -> RecordedDecision:
    return RecordedDecision(
        job_id=JobId(uuid4()),
        issue_id=IssueId(issue_id),
        kind=DecisionKind.ACCEPT,
        seen_score_version=ScoreVersion(1),
        produced_score_version=ScoreVersion(2),
        accepted_edits=edits,
    )


def _pitch_change(note: Note) -> ReplaceEvent:
    reading = NoteReading(pitch=D_4, duration=note.duration)
    return ReplaceEvent(element_id=note.element_id, replacement=reading)


def test_a_retry_keeps_every_fix_on_a_decided_bar() -> None:
    read_score = score_with_a_short_middle_measure()
    corrected_score = pre_correct_bars(read_score).score
    issue = _corrected_issue(corrected_score)
    quarter = Duration(note_value=NoteValue.QUARTER)
    first_note = _second_bar_notes(corrected_score)[0]
    shorten = ReplaceEvent(
        element_id=first_note.element_id,
        replacement=NoteReading(pitch=D_4, duration=quarter),
    )
    other_way = issue.offered_fixes()[0]
    previous_score = apply_score_edit(score=corrected_score, edit=shorten)
    previous_score = apply_suggested_fix(score=previous_score, fix=other_way)
    decisions = (
        _decision(issue_id="low_confidence:x:confidence", edits=(shorten,)),
        _decision(issue_id=issue.issue_id, edits=other_way.edits),
    )

    replay = replay_keeping_decided_bars(
        score=pre_correct_bars(read_score).score,
        previous_score=previous_score,
        decisions=decisions,
    )

    assert replay.score == previous_score
    assert replay.stale_decisions == ()


def test_a_bar_without_a_decision_is_not_taken_over() -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score

    replay = replay_keeping_decided_bars(
        score=corrected_score,
        previous_score=score_with_a_short_middle_measure(),
        decisions=(),
    )

    assert replay.score == corrected_score


def test_restoring_after_a_pitch_fix_brings_back_the_read_duration() -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score
    corrected_note = _second_bar_notes(corrected_score)[0]
    repitched_score = apply_score_edit(score=corrected_score, edit=_pitch_change(corrected_note))

    restore = _corrected_issue(repitched_score).offered_fixes()[-1]
    restored_note = _second_bar_notes(apply_suggested_fix(score=repitched_score, fix=restore))[0]

    assert restored_note.pitch == D_4
    assert restored_note.duration.note_value == NoteValue.QUARTER


def _with_second_bar(events: tuple[Event, ...]) -> Score:
    """The sample score with other events in its second bar, which is neither first nor last."""
    score = score_with_a_short_middle_measure()
    part = score.parts[0]
    voice = replace(part.measures[1].voices[0], events=events)
    measure = replace(part.measures[1], voices=(voice,))
    measures = (part.measures[0], measure, part.measures[2])
    return replace(score, parts=(replace(part, measures=measures),))


def test_rests_added_by_the_correction_are_not_confirmed() -> None:
    first, second, _ = _second_bar_notes(score_with_a_short_middle_measure())
    dotted = Duration(note_value=NoteValue.QUARTER, dots=1)
    score = _with_second_bar((replace(first, duration=dotted), replace(second, duration=dotted)))

    corrected_score = pre_correct_bars(score).score

    measure = corrected_score.parts[0].measures[1]
    added_rests = [event for event in measure.voices[0].events if isinstance(event, Rest)]
    assert added_rests
    assert all(rest.provenance == measure.provenance for rest in added_rests)


def test_a_rest_added_later_gets_an_unused_id() -> None:
    first = _second_bar_notes(score_with_a_short_middle_measure())[0]
    used_id = ElementId("P1-pg1-m2-v1-fix1")
    earlier_rest = Rest(
        element_id=used_id,
        duration=Duration(note_value=NoteValue.EIGHTH),
        provenance=first.provenance,
    )
    dotted = Duration(note_value=NoteValue.QUARTER, dots=1)
    score = _with_second_bar((replace(first, duration=dotted), earlier_rest))

    (append_fix,) = [
        fix
        for fix in _corrected_issue(score).offered_fixes()
        if any(isinstance(edit, AppendRest) for edit in fix.edits)
    ]

    new_ids = [edit.rest_id for edit in append_fix.edits if isinstance(edit, AppendRest)]
    assert new_ids
    assert used_id not in new_ids
    apply_suggested_fix(score=score, fix=append_fix)


def test_a_pitch_fix_leaves_the_read_tie_for_restoring() -> None:
    first, second, third = _second_bar_notes(score_with_a_short_middle_measure())
    score = _with_second_bar((first, second, third))
    part = score.parts[0]
    voice = replace(
        part.measures[1].voices[0],
        events_as_read=(first, second, replace(third, tied_to_next=True)),
    )
    measure = replace(part.measures[1], voices=(voice,))
    measures = (part.measures[0], measure, part.measures[2])
    corrected_score = replace(score, parts=(replace(part, measures=measures),))

    repitched_score = apply_score_edit(score=corrected_score, edit=_pitch_change(third))

    events_as_read = repitched_score.parts[0].measures[1].voices[0].events_as_read
    assert events_as_read is not None
    read_third = events_as_read[2]
    assert isinstance(read_third, Note)
    assert (read_third.pitch, read_third.tied_to_next) == (D_4, True)


def test_the_notes_of_a_corrected_bar_nobody_decided_on_are_to_be_marked() -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score

    element_ids = unconfirmed_corrected_element_ids(score=corrected_score, decisions=())

    assert element_ids == {note.element_id for note in _second_bar_notes(corrected_score)}


def test_a_decided_bar_is_no_longer_marked() -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score
    issue = _corrected_issue(corrected_score)
    keep = RecordedDecision(
        job_id=JobId(uuid4()),
        issue_id=issue.issue_id,
        kind=DecisionKind.KEEP,
        seen_score_version=ScoreVersion(1),
        produced_score_version=None,
        accepted_edits=(),
    )

    element_ids = unconfirmed_corrected_element_ids(score=corrected_score, decisions=(keep,))

    assert element_ids == frozenset()

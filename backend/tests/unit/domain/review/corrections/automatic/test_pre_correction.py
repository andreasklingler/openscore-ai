from uuid import uuid4

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.review.corrections.automatic.pre_correction import (
    pre_correct_bars,
    replay_keeping_decided_bars,
)
from app.domain.review.handling.apply_fix import apply_score_edit, apply_suggested_fix
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.review.rule_checks.rhythm.measure_duration import check_measure_duration
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.events import Note
from app.domain.score.model.score import Score
from app.storage.formats.stored_score import stored_score_from_json
from app.storage.formats.stored_score_conversion import stored_score_from_score
from app.storage.formats.stored_score_loading import score_from_stored_score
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


def test_a_score_that_adds_up_is_left_as_it_is() -> None:
    score = score_of(full_measure(0), full_measure(1))

    pre_correction = pre_correct_bars(score)

    assert pre_correction.score == score
    assert pre_correction.corrected_voice_count == 0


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


def test_restoring_after_a_pitch_fix_brings_back_the_read_duration() -> None:
    corrected_score = pre_correct_bars(score_with_a_short_middle_measure()).score
    corrected_note = _second_bar_notes(corrected_score)[0]
    repitched_score = apply_score_edit(score=corrected_score, edit=_pitch_change(corrected_note))

    restore = _corrected_issue(repitched_score).offered_fixes()[-1]
    restored_note = _second_bar_notes(apply_suggested_fix(score=repitched_score, fix=restore))[0]

    assert restored_note.pitch == D_4
    assert restored_note.duration.note_value == NoteValue.QUARTER

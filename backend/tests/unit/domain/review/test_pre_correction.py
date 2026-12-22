from dataclasses import replace

from app.domain.review.apply_fix import apply_suggested_fix
from app.domain.review.issues import ReviewIssue
from app.domain.review.pre_correction import keep_decided_bars, pre_correct_bars
from app.domain.review.rule_checks.measure_duration import check_measure_duration
from app.domain.score.duration import NoteValue
from app.domain.score.events import Note
from app.domain.score.score import Score
from app.storage.stored_score import stored_score_from_json
from app.storage.stored_score_conversion import (
    score_from_stored_score,
    stored_score_from_score,
)
from tests.sample_scores import score_with_a_short_middle_measure
from tests.unit.domain.review.rule_checks.score_builders import context_of, full_measure, score_of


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


def test_a_decided_bar_is_taken_over_from_the_previous_version() -> None:
    read_score = score_with_a_short_middle_measure()
    corrected_score = pre_correct_bars(read_score).score
    issue = _corrected_issue(corrected_score)
    restored_score = apply_suggested_fix(score=corrected_score, fix=issue.offered_fixes()[-1])
    assembled_again = pre_correct_bars(read_score).score

    kept_score = keep_decided_bars(
        score=assembled_again,
        previous_score=restored_score,
        decided_issue_ids=[issue.issue_id],
    )

    assert kept_score == restored_score


def test_a_bar_without_a_decision_is_not_taken_over() -> None:
    read_score = score_with_a_short_middle_measure()
    corrected_score = pre_correct_bars(read_score).score

    kept_score = keep_decided_bars(
        score=corrected_score, previous_score=replace(read_score), decided_issue_ids=[]
    )

    assert kept_score == corrected_score

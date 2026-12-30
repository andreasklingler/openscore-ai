from dataclasses import replace

from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.model.edits.note_edit_types import AppendRest, RemoveTie, ReplaceEvent
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.review.rule_checks.rhythm.measure_duration import check_measure_duration
from app.domain.score.basics.duration import Duration, NoteValue, TupletRatio
from app.domain.score.model.events import Event, Note
from app.domain.score.model.score import Score
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    full_measure,
    measure_with_events,
    quarter_note,
    score_of,
)

HALF = Duration(note_value=NoteValue.HALF)
EIGHTH = Duration(note_value=NoteValue.EIGHTH)
QUARTER = Duration(note_value=NoteValue.QUARTER)


def _notes(count: int, *, measure_number: int = 2) -> list[Note]:
    return [
        quarter_note(f"P1-pg1-m{measure_number}-v1-e{number}") for number in range(1, count + 1)
    ]


def _middle_measure_score(events: list[Note] | tuple[Event, ...]) -> Score:
    """Three measures, so the second is neither the first nor the last."""
    middle = measure_with_events(index=1, events=tuple(events))
    return score_of(full_measure(0), middle, full_measure(2))


def _only_issue(score: Score) -> ReviewIssue:
    issues = check_measure_duration(context_of(score))
    assert len(issues) == 1
    return issues[0]


def _assert_every_fix_fills_the_measure(score: Score) -> None:
    fixes = _only_issue(score).offered_fixes()
    assert len(fixes) > 0
    for fix in fixes:
        fixed_score = apply_suggested_fix(score=score, fix=fix)
        assert check_measure_duration(context_of(fixed_score)) == ()


def test_short_voice_offers_at_most_three_fixes_that_all_fill_the_measure() -> None:
    score = _middle_measure_score(_notes(3))

    assert len(_only_issue(score).offered_fixes()) == 3
    _assert_every_fix_fills_the_measure(score)


def test_the_least_sure_element_is_lengthened_first() -> None:
    first, second, third = _notes(3)
    unsure = replace(second, provenance=replace(second.provenance, confidence=0.4))
    score = _middle_measure_score((first, unsure, third))

    best_fix = _only_issue(score).offered_fixes()[0]

    assert best_fix.description == "Make the C4 quarter at position 2 a half"
    edit = best_fix.edits[0]
    assert isinstance(edit, ReplaceEvent)
    assert edit.element_id == unsure.element_id


def test_a_rest_is_added_to_a_short_voice_and_a_tie_into_it_is_removed() -> None:
    first, second, third = _notes(3)
    score = _middle_measure_score(
        (replace(first, duration=EIGHTH), second, replace(third, tied_to_next=True))
    )

    (fix_with_rests,) = [
        fix
        for fix in _only_issue(score).offered_fixes()
        if any(isinstance(edit, AppendRest) for edit in fix.edits)
    ]

    assert fix_with_rests.description == "Add a quarter rest and an eighth rest at the end"
    assert RemoveTie(element_id=third.element_id) in fix_with_rests.edits
    _assert_every_fix_fills_the_measure(score)


def test_a_far_too_long_voice_is_cut_at_the_end_without_leaving_a_tie() -> None:
    notes = _notes(7)
    notes[3] = replace(notes[3], tied_to_next=True)
    score = _middle_measure_score(notes)

    (only_fix,) = _only_issue(score).offered_fixes()

    assert only_fix.description == "Remove the last 3 notes and rests"
    assert RemoveTie(element_id=notes[3].element_id) in only_fix.edits
    _assert_every_fix_fills_the_measure(score)


def test_no_durations_are_worked_out_for_a_pickup_bar() -> None:
    pickup = measure_with_events(index=0, events=(quarter_note("P1-pg1-m1-v1-e1"),))
    score = score_of(pickup, full_measure(1))

    assert _only_issue(score).offered_fixes() == ()


def test_no_durations_are_worked_out_where_most_bars_do_not_fit() -> None:
    measures = [full_measure(0)]
    for index in range(1, 4):
        events = tuple(_notes(3, measure_number=index + 1))
        measures.append(measure_with_events(index=index, events=events))
    measures.append(full_measure(4))

    issues = check_measure_duration(context_of(score_of(*measures)))

    assert len(issues) == 3
    assert all(issue.offered_fixes() == () for issue in issues)


def test_no_fix_takes_a_note_out_of_its_tuplet() -> None:
    # A plain quarter in place of the triplet eighth would fill the measure exactly.
    triplet = TupletRatio(actual_notes=3, normal_notes=2)
    triplet_eighth = Duration(note_value=NoteValue.EIGHTH, tuplet=triplet)
    first, second, third, fourth = _notes(4)
    in_tuplet = replace(fourth, duration=triplet_eighth)
    score = _middle_measure_score((first, second, third, in_tuplet))

    edits = [edit for fix in _only_issue(score).offered_fixes() for edit in fix.edits]

    changed_ids = [edit.element_id for edit in edits if isinstance(edit, ReplaceEvent)]
    assert in_tuplet.element_id not in changed_ids

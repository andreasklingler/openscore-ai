from dataclasses import replace

from app.domain.review.handling.apply_fix import (
    apply_suggested_fix,
)
from app.domain.review.model.edits import (
    AppendRest,
    RemoveEvent,
    RemoveTie,
    ReplaceEvent,
)
from app.domain.review.model.issues import (
    ReviewIssue,
)
from app.domain.review.rule_checks.rhythm.measure_duration import (
    check_measure_duration,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
    TupletRatio,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    AlternativeReading,
    NoteReading,
    ProvenanceOrigin,
    RestReading,
)
from app.domain.score.model.events import (
    Event,
    Note,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    full_measure,
    measure_with_events,
    quarter_note,
    quarter_rest,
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


def test_the_rhythm_of_another_part_comes_first() -> None:
    melody = _middle_measure_score(_notes(3))
    other_events = (
        quarter_note("P2-pg1-m2-v1-e1"),
        quarter_note("P2-pg1-m2-v1-e2"),
        replace(quarter_note("P2-pg1-m2-v1-e3"), duration=HALF),
    )
    other_measures = tuple(_measure_of_second_part(measure) for measure in melody.parts[0].measures)
    other_middle = replace(other_measures[1], voices=(Voice(voice_number=1, events=other_events),))
    other_part = Part(
        element_id=ElementId("P2"),
        name="Alto",
        measures=(other_measures[0], other_middle, other_measures[2]),
    )
    score = replace(melody, parts=(*melody.parts, other_part))

    best_fix = _only_issue(score).offered_fixes()[0]

    assert best_fix.description == "Make the C4 quarter at position 3 a half"


def _measure_of_second_part(measure: Measure) -> Measure:
    measure_id = ElementId(measure.element_id.replace("P1-", "P2-"))
    events = tuple(quarter_note(f"{measure_id}-v1-e{number}") for number in range(1, 5))
    return replace(measure, element_id=measure_id, voices=(Voice(voice_number=1, events=events),))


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


def test_a_surplus_rest_can_be_removed_from_a_long_voice() -> None:
    rest = quarter_rest("P1-pg1-m2-v1-e5")
    score = _middle_measure_score((*_notes(4), rest))

    edits = [fix.edits for fix in _only_issue(score).offered_fixes()]

    assert (RemoveEvent(element_id=rest.element_id),) in edits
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


def test_no_durations_are_worked_out_for_the_bar_that_completes_the_pickup() -> None:
    score = score_of(full_measure(0), measure_with_events(index=1, events=tuple(_notes(3))))

    assert _only_issue(score).offered_fixes() == ()


def test_no_durations_are_worked_out_where_all_voices_stop_together() -> None:
    melody = _middle_measure_score(_notes(2))
    second_voice = Voice(
        voice_number=2,
        events=(
            quarter_note("P1-pg1-m2-v2-e1"),
            quarter_note("P1-pg1-m2-v2-e2"),
        ),
    )
    middle = melody.parts[0].measures[1]
    middle = replace(middle, voices=(*middle.voices, second_voice))
    measures = (melody.parts[0].measures[0], middle, melody.parts[0].measures[2])
    score = replace(melody, parts=(replace(melody.parts[0], measures=measures),))

    issues = check_measure_duration(context_of(score))

    assert [issue.offered_fixes() for issue in issues] == [(), ()]


def test_no_durations_are_worked_out_where_most_bars_do_not_fit() -> None:
    measures = [full_measure(0)]
    for index in range(1, 4):
        events = tuple(_notes(3, measure_number=index + 1))
        measures.append(measure_with_events(index=index, events=events))
    measures.append(full_measure(4))

    issues = check_measure_duration(context_of(score_of(*measures)))

    assert len(issues) == 3
    assert all(issue.offered_fixes() == () for issue in issues)


def test_no_durations_are_worked_out_for_a_padded_measure() -> None:
    middle = measure_with_events(index=1, events=tuple(_notes(3)))
    padded = replace(middle, provenance=replace(middle.provenance, origin=ProvenanceOrigin.PADDED))
    score = score_of(full_measure(0), padded, full_measure(2))

    assert _only_issue(score).offered_fixes() == ()


def test_a_rest_is_not_offered_as_a_longer_full_measure_rest() -> None:
    score = _middle_measure_score((quarter_rest("P1-pg1-m2-v1-e9"), *_notes(2)))

    replacements = [
        edit.replacement
        for fix in _only_issue(score).offered_fixes()
        for edit in fix.edits
        if isinstance(edit, ReplaceEvent) and isinstance(edit.replacement, RestReading)
    ]

    assert all(not replacement.is_full_measure for replacement in replacements)


def test_removing_a_rest_also_removes_the_tie_into_it() -> None:
    first, second, third, fourth = _notes(4)
    rest = quarter_rest("P1-pg1-m2-v1-e9")
    tied = replace(third, tied_to_next=True)
    score = _middle_measure_score((first, second, tied, rest, fourth))

    (removal,) = [
        fix
        for fix in _only_issue(score).offered_fixes()
        if RemoveEvent(element_id=rest.element_id) in fix.edits
    ]

    assert RemoveTie(element_id=tied.element_id) in removal.edits
    _assert_every_fix_fills_the_measure(score)


def test_no_cut_is_offered_where_rests_cannot_fill_the_gap() -> None:
    first, *others = _notes(6)
    short_dotted = Duration(note_value=NoteValue.SIXTY_FOURTH, dots=1)
    score = _middle_measure_score((replace(first, duration=short_dotted), *others))

    assert _only_issue(score).offered_fixes() == ()


def test_alternative_readings_that_read_the_same_name_their_position() -> None:
    first, second, third = _notes(3)
    half_reading = NoteReading(pitch=first.pitch, duration=HALF)
    alternative = AlternativeReading(reading=half_reading, confidence=0.3)
    unsure_notes = [
        replace(note, provenance=replace(note.provenance, alternative_readings=(alternative,)))
        for note in (first, second)
    ]
    score = _middle_measure_score((*unsure_notes, third))

    descriptions = [fix.description for fix in _only_issue(score).offered_fixes()]

    assert descriptions[:2] == [
        "Change to C4 half at position 1",
        "Change to C4 half at position 2",
    ]


def test_an_eighth_takes_the_article_an() -> None:
    first, second, third, fourth = _notes(4)
    dotted = replace(first, duration=Duration(note_value=NoteValue.QUARTER, dots=1))
    score = _middle_measure_score((dotted, second, third, fourth))

    descriptions = [fix.description for fix in _only_issue(score).offered_fixes()]

    assert "Make the C4 quarter at position 2 an eighth" in descriptions


def test_removing_either_of_two_equal_rests_is_offered_once() -> None:
    rests = (quarter_rest("P1-pg1-m2-v1-e8"), quarter_rest("P1-pg1-m2-v1-e9"))
    score = _middle_measure_score((*_notes(3), *rests))

    removals = [
        fix
        for fix in _only_issue(score).offered_fixes()
        if any(isinstance(edit, RemoveEvent) for edit in fix.edits)
    ]

    assert len(removals) == 1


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

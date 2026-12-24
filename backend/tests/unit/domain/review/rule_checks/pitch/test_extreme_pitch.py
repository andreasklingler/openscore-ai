from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.review.model.issues import IssueLevel
from app.domain.review.rule_checks.pitch.extreme_pitch import check_extreme_pitch
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.signatures import Clef, StaffClef
from app.domain.score.instruments.transposition import Transposition
from app.domain.score.marks.directions import ClefChange, DirectionPlace
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    full_measure,
    measure_with_events,
    quarter_note,
    quarter_rest,
    score_of,
)

NOTE_ID = ElementId("P1-pg1-m1-v1-e1")
D_7 = Pitch(step=Step.D, alteration=0, octave=7)
G_0 = Pitch(step=Step.G, alteration=0, octave=0)
G_2 = Pitch(step=Step.G, alteration=0, octave=2)


def _score_with_one_note(*, pitch: Pitch, clef: Clef | None) -> Score:
    note = replace(quarter_note(NOTE_ID), pitch=pitch)
    events = (
        note,
        quarter_rest("P1-pg1-m1-v1-e2"),
        quarter_rest("P1-pg1-m1-v1-e3"),
        quarter_rest("P1-pg1-m1-v1-e4"),
    )
    printed_clefs = () if clef is None else (StaffClef(staff_number=1, clef=clef),)
    measure: Measure = replace(
        measure_with_events(index=0, events=events), printed_clefs=printed_clefs
    )
    return score_of(measure)


def test_notes_on_and_near_the_staff_have_no_issues() -> None:
    context = context_of(score_of(full_measure(0), full_measure(1)))

    issues = check_extreme_pitch(context)

    assert issues == ()


def test_note_needing_more_ledger_lines_above_the_staff_is_reported() -> None:
    context = context_of(_score_with_one_note(pitch=D_7, clef=Clef.TREBLE))

    issues = check_extreme_pitch(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "extreme_pitch:P1-pg1-m1-v1-e1:range"
    assert only_issue.level == IssueLevel.ELEMENT
    assert only_issue.target_id == NOTE_ID
    assert only_issue.message == (
        "This D7 needs 6 ledger lines above the staff. Please check its pitch and the clef."
    )
    assert only_issue.suggested_action is None


def test_note_far_below_the_staff_is_reported() -> None:
    context = context_of(_score_with_one_note(pitch=G_0, clef=Clef.BASS))

    issues = check_extreme_pitch(context)

    assert issues[0].message == (
        "This G0 needs 7 ledger lines below the staff. Please check its pitch and the clef."
    )


def test_treble_octave_down_clef_accepts_low_tenor_notes() -> None:
    treble_context = context_of(_score_with_one_note(pitch=G_2, clef=Clef.TREBLE))
    tenor_context = context_of(_score_with_one_note(pitch=G_2, clef=Clef.TREBLE_OCTAVE_DOWN))

    treble_issues = check_extreme_pitch(treble_context)
    tenor_issues = check_extreme_pitch(tenor_context)

    assert len(treble_issues) == 1
    assert tenor_issues == ()


E_3 = Pitch(step=Step.E, alteration=0, octave=3)
G_3 = Pitch(step=Step.G, alteration=0, octave=3)


def _score_in_part_named(*, part_name: str, pitch: Pitch, clef: Clef | None) -> Score:
    score = _score_with_one_note(pitch=pitch, clef=clef)
    named_part = replace(score.parts[0], name=part_name)
    return replace(score, parts=(named_part,))


def test_note_below_the_voice_range_is_reported_even_on_the_staff() -> None:
    score = _score_in_part_named(part_name="Sopran", pitch=E_3, clef=Clef.TREBLE)
    context = context_of(score)

    issues = check_extreme_pitch(context)

    only_issue = issues[0]
    assert len(issues) == 1
    assert only_issue.issue_id == "extreme_pitch:P1-pg1-m1-v1-e1:range"
    assert only_issue.target_id == NOTE_ID
    assert only_issue.message == (
        "This E3 is below the usual soprano range (G3 to C6). Please check its pitch and the clef."
    )
    assert only_issue.suggested_action is None


def test_note_with_both_findings_gets_one_issue_naming_both() -> None:
    score = _score_in_part_named(part_name="Bass", pitch=G_0, clef=Clef.BASS)
    context = context_of(score)

    issues = check_extreme_pitch(context)

    assert len(issues) == 1
    assert issues[0].message == (
        "This G0 needs 7 ledger lines below the staff and is below the usual bass range "
        "(C2 to F4). Please check its pitch and the clef."
    )


@pytest.mark.parametrize(
    ("changed_staff", "flagged_ids"),
    [
        (1, ["P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e2"]),
        (2, ["P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e2", "P1-pg1-m1-v1-e3", "P1-pg1-m1-v1-e4"]),
    ],
)
def test_a_clef_change_counts_from_its_place_on_its_own_staff(
    changed_staff: int, flagged_ids: list[str]
) -> None:
    low_notes = tuple(
        replace(quarter_note(f"P1-pg1-m1-v1-e{number}"), pitch=G_2) for number in range(1, 5)
    )
    change = ClefChange(
        place=DirectionPlace(offset=Fraction(1, 2), staff_number=changed_staff), clef=Clef.BASS
    )
    measure = replace(measure_with_events(index=0, events=low_notes), directions=(change,))

    issues = check_extreme_pitch(context_of(score_of(measure)))

    assert [issue.target_id for issue in issues] == flagged_ids


def _score_of_instrument(
    *, instrument: Instrument, pitch: Pitch, transposition: Transposition | None = None
) -> Score:
    score = _score_with_one_note(pitch=pitch, clef=Clef.TREBLE)
    part = replace(score.parts[0], instrument=instrument, transposition=transposition)
    return replace(score, parts=(part,))


def test_the_instrument_range_is_checked_by_the_pitch_that_sounds() -> None:
    octave_down = Transposition(diatonic_steps=-7, semitones=-12)
    written = Pitch(step=Step.C, alteration=0, octave=4)
    score = _score_of_instrument(
        instrument=Instrument.VIOLIN, pitch=written, transposition=octave_down
    )

    (issue,) = check_extreme_pitch(context_of(score))

    assert "sounds as C3, which is below what a violin can play" in issue.message

"""Rule checks on a keyboard part: two staves, their voices numbered 1 and 3."""

from dataclasses import replace

import pytest

from app.domain.review.rule_checks.basics.check_context import (
    CheckContext,
)
from app.domain.review.rule_checks.pitch.extreme_pitch import (
    check_extreme_pitch,
)
from app.domain.review.rule_checks.pitch.tie_target import (
    check_tie_target,
)
from app.domain.review.rule_checks.rhythm.measure_duration import (
    check_measure_duration,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    Clef,
    StaffClef,
)
from app.domain.score.model.events import (
    Event,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Score,
)
from tests.unit.domain.review.rule_checks.score_builders import (
    context_of,
    four_quarter_notes,
    measure_with_events,
    quarter_note,
    score_of,
)

LOWER_VOICE_NUMBER = 3
D_7 = Pitch(step=Step.D, alteration=0, octave=7)
D_9 = Pitch(step=Step.D, alteration=0, octave=9)


def _grand_staff_measure(*, upper: tuple[Event, ...], lower: tuple[Event, ...]) -> Measure:
    measure = measure_with_events(index=0, events=upper)
    lower_voice = Voice(voice_number=LOWER_VOICE_NUMBER, staff_number=2, events=lower)
    clefs = (*measure.printed_clefs, StaffClef(staff_number=2, clef=Clef.BASS))
    return replace(measure, voices=(*measure.voices, lower_voice), printed_clefs=clefs)


def _lower_notes() -> tuple[Event, ...]:
    return four_quarter_notes("P1-pg1-m1-v3")


def _context(*, measure: Measure, instrument: Instrument | None = Instrument.ORGAN) -> CheckContext:
    score: Score = score_of(measure)
    part = replace(score.parts[0], instrument=instrument)
    return context_of(replace(score, parts=(part,)))


def test_a_full_grand_staff_measure_has_no_duration_or_tie_issue() -> None:
    measure = _grand_staff_measure(upper=four_quarter_notes("P1-pg1-m1-v1"), lower=_lower_notes())
    context = _context(measure=measure)

    assert check_measure_duration(context) == ()
    assert check_tie_target(context) == ()


def test_a_short_voice_on_the_lower_staff_is_reported_for_that_voice() -> None:
    measure = _grand_staff_measure(
        upper=four_quarter_notes("P1-pg1-m1-v1"), lower=_lower_notes()[:3]
    )

    issues = check_measure_duration(_context(measure=measure))

    assert [issue.issue_id for issue in issues] == ["measure_duration:P1-pg1-m1:3"]


def test_a_tie_on_one_staff_does_not_reach_a_note_of_the_other() -> None:
    first, *rest = _lower_notes()
    last_upper = replace(quarter_note("P1-pg1-m1-v1-e4"), tied_to_next=True)
    measure = _grand_staff_measure(
        upper=(*four_quarter_notes("P1-pg1-m1-v1")[:3], last_upper), lower=(first, *rest)
    )

    issues = check_tie_target(_context(measure=measure))

    assert [issue.target_id for issue in issues] == ["P1-pg1-m1-v1-e4"]


@pytest.mark.parametrize("instrument", [Instrument.ORGAN, None])
def test_an_instrument_note_far_off_the_staff_is_not_reported(
    instrument: Instrument | None,
) -> None:
    high_note = replace(quarter_note("P1-pg1-m1-v1-e1"), pitch=D_7)
    upper = (high_note, *four_quarter_notes("P1-pg1-m1-v1")[1:])
    measure = _grand_staff_measure(upper=upper, lower=_lower_notes())

    assert check_extreme_pitch(_context(measure=measure, instrument=instrument)) == ()


def test_an_instrument_note_absurdly_far_off_the_staff_is_still_reported() -> None:
    high_note = replace(quarter_note("P1-pg1-m1-v1-e1"), pitch=D_9)
    upper = (high_note, *four_quarter_notes("P1-pg1-m1-v1")[1:])
    measure = _grand_staff_measure(upper=upper, lower=_lower_notes())

    issues = check_extreme_pitch(_context(measure=measure))

    assert [issue.target_id for issue in issues] == ["P1-pg1-m1-v1-e1"]


def test_a_single_staff_instrument_note_far_off_the_staff_is_not_reported() -> None:
    high_note = replace(quarter_note("P1-pg1-m1-v1-e1"), pitch=D_7)
    measure = measure_with_events(
        index=0, events=(high_note, *four_quarter_notes("P1-pg1-m1-v1")[1:])
    )
    context = _context(measure=measure, instrument=Instrument.FLUTE)

    assert check_extreme_pitch(context) == ()

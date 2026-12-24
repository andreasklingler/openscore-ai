"""Range checks per voice line of a shared part, and clefs that do not fit the voices."""

from dataclasses import replace

import pytest

from app.domain.review.model.issues import (
    IssueLevel,
)
from app.domain.review.rule_checks.basics.check_context import (
    CheckContext,
)
from app.domain.review.rule_checks.pitch.extreme_pitch import (
    check_extreme_pitch,
)
from app.domain.review.rule_checks.pitch.voice_clef import (
    check_voice_clef,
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
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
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
    score_of,
)

SOPRANO_AND_ALTO = (
    VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO),
    VoiceLineType(voice_number=2, voice_type=VoiceType.ALTO),
)
HIGH_G5 = Pitch(step=Step.G, alteration=0, octave=5)


def shared_measure_of_high_notes() -> Measure:
    """One measure with a G5 in both voices: usual for a soprano, too high for an alto."""
    upper_note = replace(quarter_note("P1-pg1-m1-v1-e1"), pitch=HIGH_G5)
    lower_note = replace(quarter_note("P1-pg1-m1-v2-e1"), pitch=HIGH_G5)
    measure = measure_with_events(index=0, events=(upper_note,))
    second_voice = Voice(voice_number=2, events=(lower_note,))
    return replace(measure, voices=(*measure.voices, second_voice))


def measure_with_clef(*, index: int, clef: Clef) -> Measure:
    staff_clef = StaffClef(staff_number=1, clef=clef)
    return replace(full_measure(index), printed_clefs=(staff_clef,))


def part_named(*, name: str, measures: tuple[Measure, ...]) -> Part:
    return replace(score_of(*measures).parts[0], name=name)


def context_of_part(part: Part) -> CheckContext:
    return context_of(Score(parts=(part,)))


def test_each_voice_line_of_a_shared_part_has_its_own_range() -> None:
    part = part_named(name="S/A", measures=(shared_measure_of_high_notes(),))
    shared_part = replace(part, voice_line_types=SOPRANO_AND_ALTO)

    issues = check_extreme_pitch(context_of_part(shared_part))

    assert [issue.target_id for issue in issues] == ["P1-pg1-m1-v2-e1"]
    assert "usual alto range" in issues[0].message


def test_a_bass_clef_in_a_soprano_part_is_reported_once_where_it_starts() -> None:
    measures = (
        measure_with_clef(index=0, clef=Clef.BASS),
        measure_with_clef(index=1, clef=Clef.BASS),
        measure_with_clef(index=2, clef=Clef.TREBLE),
        measure_with_clef(index=3, clef=Clef.BASS),
    )
    soprano = part_named(name="Soprano", measures=measures)

    issues = check_voice_clef(context_of_part(soprano))

    assert [issue.target_id for issue in issues] == ["P1-pg1-m1", "P1-pg1-m4"]
    assert issues[0].level is IssueLevel.MEASURE
    assert issues[0].message == (
        "A bass clef is unusual for a soprano part. Please check the clef."
    )


def bass_clef_part(name: str) -> Part:
    return part_named(name=name, measures=(measure_with_clef(index=0, clef=Clef.BASS),))


def test_a_shared_staff_clef_that_suits_one_of_its_voices_is_fine() -> None:
    tenor_and_bass = (
        VoiceLineType(voice_number=1, voice_type=VoiceType.TENOR),
        VoiceLineType(voice_number=2, voice_type=VoiceType.BASS),
    )
    shared_part = replace(bass_clef_part("T/B"), voice_line_types=tenor_and_bass)

    assert check_voice_clef(context_of_part(shared_part)) == ()


def test_a_shared_staff_clef_that_suits_none_of_its_voices_is_reported() -> None:
    shared_part = replace(bass_clef_part("S/A"), voice_line_types=SOPRANO_AND_ALTO)

    (issue,) = check_voice_clef(context_of_part(shared_part))

    assert issue.message == (
        "A bass clef is unusual for a soprano and alto part. Please check the clef."
    )


@pytest.mark.parametrize(
    ("name", "clef", "message_start"),
    [
        ("Alto", Clef.BASS, "A bass clef is unusual for an alto part."),
        ("Soprano", Clef.ALTO, "An alto clef is unusual for a soprano part."),
    ],
)
def test_the_clef_message_uses_the_right_article(name: str, clef: Clef, message_start: str) -> None:
    part = part_named(name=name, measures=(measure_with_clef(index=0, clef=clef),))

    (issue,) = check_voice_clef(context_of_part(part))

    assert issue.message.startswith(message_start)


def test_two_voices_of_one_type_are_named_once() -> None:
    two_sopranos = (
        VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO),
        VoiceLineType(voice_number=2, voice_type=VoiceType.SOPRANO),
    )
    shared_part = replace(bass_clef_part("S1/S2"), voice_line_types=two_sopranos)

    (issue,) = check_voice_clef(context_of_part(shared_part))

    assert "for a soprano part" in issue.message


def test_an_instrument_part_named_like_a_voice_gets_no_clef_check() -> None:
    saxophone_part = replace(
        part_named(name="Alto saxophone", measures=(measure_with_clef(index=0, clef=Clef.BASS),)),
        instrument=Instrument.SAXOPHONE,
    )

    assert check_voice_clef(context_of_part(saxophone_part)) == ()


def test_a_clef_on_a_second_staff_is_not_checked() -> None:
    treble_above_bass = (
        StaffClef(staff_number=1, clef=Clef.TREBLE),
        StaffClef(staff_number=2, clef=Clef.BASS),
    )
    measure = replace(full_measure(0), printed_clefs=treble_above_bass)
    soprano = part_named(name="Soprano", measures=(measure,))

    assert check_voice_clef(context_of_part(soprano)) == ()


def test_a_part_without_a_known_voice_gets_no_clef_check() -> None:
    melody = bass_clef_part("Melody")

    assert check_voice_clef(context_of_part(melody)) == ()

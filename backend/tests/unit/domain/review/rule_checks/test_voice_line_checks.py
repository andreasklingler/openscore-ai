"""Range checks per voice line of a shared part, and clefs that do not fit the voices."""

from dataclasses import replace

from app.domain.review.issues import IssueLevel
from app.domain.review.rule_checks.check_context import CheckContext
from app.domain.review.rule_checks.extreme_pitch import check_extreme_pitch
from app.domain.review.rule_checks.voice_clef import check_voice_clef
from app.domain.score.measure import Measure, Voice
from app.domain.score.pitch import Pitch, Step
from app.domain.score.score import Part, Score
from app.domain.score.signatures import Clef, StaffClef
from app.domain.score.voice_type import VoiceLineType, VoiceType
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


def part_named(name: str, *, measures: tuple[Measure, ...]) -> Part:
    return replace(score_of(*measures).parts[0], name=name)


def context_of_part(part: Part) -> CheckContext:
    return context_of(Score(parts=(part,)))


def test_each_voice_line_of_a_shared_part_has_its_own_range() -> None:
    part = part_named("S/A", measures=(shared_measure_of_high_notes(),))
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
    soprano = part_named("Soprano", measures=measures)

    issues = check_voice_clef(context_of_part(soprano))

    assert [issue.target_id for issue in issues] == ["P1-pg1-m1", "P1-pg1-m4"]
    assert issues[0].level is IssueLevel.MEASURE
    assert issues[0].message == (
        "A bass clef is unusual for a soprano part. Please check the clef."
    )


def test_a_shared_staff_clef_needs_to_suit_only_one_of_its_voices() -> None:
    tenor_and_bass = (
        VoiceLineType(voice_number=1, voice_type=VoiceType.TENOR),
        VoiceLineType(voice_number=2, voice_type=VoiceType.BASS),
    )
    part = part_named("T/B", measures=(measure_with_clef(index=0, clef=Clef.BASS),))
    soprano_and_alto = part_named("S/A", measures=(measure_with_clef(index=0, clef=Clef.BASS),))

    fitting = replace(part, voice_line_types=tenor_and_bass)
    unfitting = replace(soprano_and_alto, voice_line_types=SOPRANO_AND_ALTO)

    assert check_voice_clef(context_of_part(fitting)) == ()
    issues = check_voice_clef(context_of_part(unfitting))
    assert "soprano and alto part" in issues[0].message


def test_a_part_without_a_known_voice_gets_no_clef_check() -> None:
    melody = part_named("Melody", measures=(measure_with_clef(index=0, clef=Clef.BASS),))

    assert check_voice_clef(context_of_part(melody)) == ()

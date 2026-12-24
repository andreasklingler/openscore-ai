from dataclasses import replace
from fractions import Fraction

from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.exporters.sound.sounding_notes import (
    SoundingNote,
    SoundingVoiceLine,
    measure_start_times,
    sounding_voice_lines,
)
from tests.unit.exporters.score_builders import (
    C4,
    D4,
    E4,
    G4,
    HALF,
    measure_of,
    note_of,
    rest_of,
    score_of,
    tied_note_of,
)


def test_measures_start_by_time_signature_with_four_four_before_the_first() -> None:
    four_four_by_default = measure_of(index=0, events=())
    three_four = replace(
        measure_of(index=1, events=()), printed_time_signature=TimeSignature(beats=3, beat_unit=4)
    )
    still_three_four = measure_of(index=2, events=())
    score = score_of((four_four_by_default, three_four, still_three_four))

    start_times = measure_start_times(score.parts[0])

    assert start_times == (Fraction(0), Fraction(1), Fraction(7, 4))


def test_measure_with_too_few_notes_still_lasts_its_full_length() -> None:
    one_quarter_only = measure_of(
        index=0, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4),)
    )
    next_measure = measure_of(index=1, events=(note_of(element_id="P1-pg1-m2-v1-e1", pitch=D4),))
    score = score_of((one_quarter_only, next_measure))

    voice_lines = sounding_voice_lines(score.parts[0])

    second_note = voice_lines[0].notes[1]
    assert second_note.start == Fraction(1)


def test_notes_follow_each_other_and_rests_leave_gaps() -> None:
    events = (
        note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4),
        rest_of(element_id="P1-pg1-m1-v1-e2"),
        note_of(element_id="P1-pg1-m1-v1-e3", pitch=E4, duration=HALF),
    )
    score = score_of((measure_of(index=0, events=events),))

    voice_lines = sounding_voice_lines(score.parts[0])

    expected_notes = (
        SoundingNote(pitch=C4, start=Fraction(0), length=Fraction(1, 4)),
        SoundingNote(pitch=E4, start=Fraction(1, 2), length=Fraction(1, 2)),
    )
    assert voice_lines == (SoundingVoiceLine(voice_number=1, notes=expected_notes),)


def test_tied_notes_sound_as_one_note_across_the_bar_line() -> None:
    first_measure = measure_of(
        index=0,
        events=(
            note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4, duration=HALF),
            tied_note_of(element_id="P1-pg1-m1-v1-e2", pitch=G4, duration=HALF),
        ),
    )
    second_measure = measure_of(
        index=1,
        events=(
            tied_note_of(element_id="P1-pg1-m2-v1-e1", pitch=G4),
            note_of(element_id="P1-pg1-m2-v1-e2", pitch=G4),
        ),
    )
    score = score_of((first_measure, second_measure))

    voice_lines = sounding_voice_lines(score.parts[0])

    expected_notes = (
        SoundingNote(pitch=C4, start=Fraction(0), length=Fraction(1, 2)),
        SoundingNote(pitch=G4, start=Fraction(1, 2), length=Fraction(1)),
    )
    assert voice_lines[0].notes == expected_notes


def test_each_voice_line_sounds_on_its_own() -> None:
    upper_voice = Voice(voice_number=1, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),))
    lower_voice = Voice(voice_number=2, events=(note_of(element_id="P1-pg1-m1-v2-e1", pitch=C4),))
    measure = replace(measure_of(index=0, events=()), voices=(lower_voice, upper_voice))
    score = score_of((measure,))

    voice_lines = sounding_voice_lines(score.parts[0])

    assert [voice_line.voice_number for voice_line in voice_lines] == [1, 2]
    assert voice_lines[0].notes[0].pitch == G4
    assert voice_lines[1].notes[0].pitch == C4

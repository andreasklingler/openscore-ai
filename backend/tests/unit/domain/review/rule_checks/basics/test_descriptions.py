from fractions import Fraction

import pytest

from app.domain.review.rule_checks.basics.descriptions import (
    describe_beat_count,
    describe_clef,
    describe_duration,
    describe_key_signature,
    describe_pitch,
    describe_reading,
    describe_time_signature,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
    TupletRatio,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
    RestReading,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    TimeSignature,
)

F_SHARP_4 = Pitch(step=Step.F, alteration=1, octave=4)
B_DOUBLE_FLAT_3 = Pitch(step=Step.B, alteration=-2, octave=3)
DOTTED_QUARTER = Duration(note_value=NoteValue.QUARTER, dots=1)
HALF = Duration(note_value=NoteValue.HALF)


def test_pitch_is_described_with_accidental_and_octave() -> None:
    assert describe_pitch(F_SHARP_4) == "F#4"
    assert describe_pitch(B_DOUBLE_FLAT_3) == "Bbb3"


def test_duration_is_described_in_words() -> None:
    double_dotted_thirty_second = Duration(note_value=NoteValue.THIRTY_SECOND, dots=2)

    assert describe_duration(DOTTED_QUARTER) == "dotted quarter"
    assert describe_duration(double_dotted_thirty_second) == "double-dotted thirty-second"


def test_note_reading_is_described_with_pitch_duration_and_tie() -> None:
    plain_reading = NoteReading(pitch=F_SHARP_4, duration=DOTTED_QUARTER)
    tied_reading = NoteReading(pitch=F_SHARP_4, duration=HALF, tied_to_next=True)

    assert describe_reading(plain_reading) == "F#4 dotted quarter"
    assert describe_reading(tied_reading) == "F#4 half, tied"


def test_rest_reading_is_described_by_its_duration_or_as_full_measure() -> None:
    half_rest = RestReading(duration=HALF)
    full_measure_rest = RestReading(duration=HALF, is_full_measure=True)

    assert describe_reading(half_rest) == "half rest"
    assert describe_reading(full_measure_rest) == "full-measure rest"


@pytest.mark.parametrize(
    ("fifths", "expected_text"),
    [(0, "no sharps or flats"), (1, "1 sharp"), (3, "3 sharps"), (-1, "1 flat"), (-2, "2 flats")],
)
def test_key_signature_is_described_by_its_sharps_or_flats(fifths: int, expected_text: str) -> None:
    assert describe_key_signature(KeySignature(fifths=fifths)) == expected_text


def test_clef_and_time_signature_are_described_as_musicians_say_them() -> None:
    assert describe_clef(Clef.TREBLE_OCTAVE_DOWN) == "treble octave down clef"
    assert describe_time_signature(TimeSignature(beats=6, beat_unit=8)) == "6/8"


@pytest.mark.parametrize(
    ("beat_count", "expected_text"),
    [(Fraction(3), "3"), (Fraction(5, 2), "2 1/2"), (Fraction(1, 2), "1/2"), (Fraction(0), "0")],
)
def test_beat_count_is_described_as_a_whole_or_mixed_number(
    beat_count: Fraction, expected_text: str
) -> None:
    assert describe_beat_count(beat_count) == expected_text


def test_a_note_in_a_tuplet_names_the_ratio() -> None:
    triplet = TupletRatio(actual_notes=3, normal_notes=2)

    words = describe_duration(Duration(note_value=NoteValue.EIGHTH, tuplet=triplet))

    assert words == "3:2 eighth"

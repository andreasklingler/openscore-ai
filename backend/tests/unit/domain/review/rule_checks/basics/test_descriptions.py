from app.domain.review.rule_checks.basics.descriptions import (
    describe_clef,
    describe_reading,
    describe_time_signature,
)
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading, RestReading
from app.domain.score.basics.signatures import Clef, TimeSignature

F_SHARP_4 = Pitch(step=Step.F, alteration=1, octave=4)
DOTTED_QUARTER = Duration(note_value=NoteValue.QUARTER, dots=1)
HALF = Duration(note_value=NoteValue.HALF)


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


def test_clef_and_time_signature_are_described_as_musicians_say_them() -> None:
    assert describe_clef(Clef.TREBLE_OCTAVE_DOWN) == "treble octave down clef"
    assert describe_time_signature(TimeSignature(beats=6, beat_unit=8)) == "6/8"

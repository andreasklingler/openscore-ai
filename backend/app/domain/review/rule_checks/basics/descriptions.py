"""Short English descriptions of pitches, durations, readings and signs, for issue messages.

Examples: `F#4`, `dotted quarter`, `Bb3 half, tied`, `full-measure rest`, `2 sharps`.
"""

from fractions import Fraction
from typing import assert_never

from app.domain.score.basics.duration import (
    Duration,
)
from app.domain.score.basics.pitch import (
    Pitch,
)
from app.domain.score.basics.provenance import (
    EventReading,
    NoteReading,
    RestReading,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    TimeSignature,
)

_ALTERATION_SIGNS: dict[int, str] = {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}

_DOT_WORDS: dict[int, str] = {0: "", 1: "dotted ", 2: "double-dotted "}


def describe_pitch(pitch: Pitch) -> str:
    """Return a pitch as letter, accidental and octave, e.g. `F#4` or `Bb3`.

    Args:
        pitch: The pitch to describe.

    Returns:
        The short pitch name.
    """
    alteration_sign = _ALTERATION_SIGNS[pitch.alteration]
    return f"{pitch.step}{alteration_sign}{pitch.octave}"


def describe_duration(duration: Duration) -> str:
    """Return a duration in words, e.g. `quarter`, `dotted half` or `3:2 eighth`.

    Args:
        duration: The duration to describe.

    Returns:
        The duration in words.
    """
    dot_words = _DOT_WORDS[duration.dots]
    note_value_words = duration.note_value.value.replace("_", "-")
    tuplet = duration.tuplet
    tuplet_words = "" if tuplet is None else f"{tuplet.actual_notes}:{tuplet.normal_notes} "
    return f"{tuplet_words}{dot_words}{note_value_words}"


def describe_reading(reading: EventReading) -> str:
    """Return a note or rest reading in words, e.g. `F#4 quarter, tied` or `half rest`.

    Args:
        reading: The reading to describe.

    Returns:
        The reading in words.
    """
    match reading:
        case NoteReading():
            note_text = f"{describe_pitch(reading.pitch)} {describe_duration(reading.duration)}"
            if reading.tied_to_next:
                return f"{note_text}, tied"
            return note_text
        case RestReading():
            if reading.is_full_measure:
                return "full-measure rest"
            return f"{describe_duration(reading.duration)} rest"
        case _:
            assert_never(reading)


def describe_key_signature(key_signature: KeySignature) -> str:
    """Return a key signature as its number of sharps or flats, e.g. `2 sharps` or `1 flat`.

    Args:
        key_signature: The key signature to describe.

    Returns:
        The key signature in words.
    """
    if key_signature.fifths == 0:
        return "no sharps or flats"
    sign_count = abs(key_signature.fifths)
    sign_name = "sharp" if key_signature.fifths > 0 else "flat"
    plural_ending = "" if sign_count == 1 else "s"
    return f"{sign_count} {sign_name}{plural_ending}"


def describe_clef(clef: Clef) -> str:
    """Return a clef in words, e.g. `treble clef` or `treble octave down clef`.

    Args:
        clef: The clef to describe.

    Returns:
        The clef in words.
    """
    clef_words = clef.value.replace("_", " ")
    return f"{clef_words} clef"


def describe_time_signature(time_signature: TimeSignature) -> str:
    """Return a time signature as written, e.g. `3/4`.

    Args:
        time_signature: The time signature to describe.

    Returns:
        The time signature as upper and lower number.
    """
    return f"{time_signature.beats}/{time_signature.beat_unit}"


def describe_beat_count(beat_count: Fraction) -> str:
    """Return a number of beats as a whole or mixed number, e.g. `3`, `2 1/2` or `1/2`.

    Args:
        beat_count: The number of beats, not negative.

    Returns:
        The number in words a musician reads easily.
    """
    whole_beats = beat_count.numerator // beat_count.denominator
    remaining_beats = beat_count - whole_beats
    if remaining_beats == 0:
        return str(whole_beats)
    if whole_beats == 0:
        return str(remaining_beats)
    return f"{whole_beats} {remaining_beats}"

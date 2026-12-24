"""Where a pitch sits on a five-line staff, and how many ledger lines it needs.

A staff position counts diatonic steps (lines and spaces) above the bottom staff line: the
bottom line is 0, the space above it 1, the top line 8. Accidentals do not move a note on the
staff, so the alteration is ignored.
"""

from typing import assert_never

from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
)

BOTTOM_LINE_POSITION = 0
"""The staff position of the bottom staff line."""

TOP_LINE_POSITION = 8
"""The staff position of the top staff line: five lines are four steps of two apart."""

STEPS_PER_OCTAVE = 7
STEPS_PER_LEDGER_LINE = 2
"""Ledger lines sit on every second staff position, like staff lines."""

_STEP_ORDER: tuple[Step, ...] = (Step.C, Step.D, Step.E, Step.F, Step.G, Step.A, Step.B)

SHARPS_IN_KEY_ORDER: tuple[Step, ...] = (Step.F, Step.C, Step.G, Step.D, Step.A, Step.E, Step.B)
"""The order in which key signatures add sharps."""

FLATS_IN_KEY_ORDER: tuple[Step, ...] = tuple(reversed(SHARPS_IN_KEY_ORDER))
"""The order in which key signatures add flats: the sharps' order reversed."""


def staff_position(*, pitch: Pitch, clef: Clef) -> int:
    """Return the staff position of a written pitch under a clef.

    Args:
        pitch: The written pitch.
        clef: The clef in force on the staff.

    Returns:
        Diatonic steps above the bottom staff line: 0 is the bottom line, 8 the top line,
        negative values lie below the staff. Middle C under a treble clef is -2.
    """
    bottom_line_pitch = _bottom_line_pitch(clef)
    pitch_steps = _diatonic_steps_from_c0(pitch)
    bottom_line_steps = _diatonic_steps_from_c0(bottom_line_pitch)
    return pitch_steps - bottom_line_steps


def pitch_at_staff_position(
    *, position: int, clef: Clef, key_signature: KeySignature | None
) -> Pitch:
    """Return the pitch a note head at a staff position has, without an accidental of its own.

    The inverse of `staff_position`: the letter and octave come from the position and the clef,
    the alteration from the key signature.

    Args:
        position: Diatonic steps above the bottom staff line.
        clef: The clef in force on the staff.
        key_signature: The key signature in force, or None for none (C major).

    Returns:
        The written pitch.
    """
    bottom_line_steps = _diatonic_steps_from_c0(_bottom_line_pitch(clef))
    pitch_steps = bottom_line_steps + position
    octave, step_in_octave = divmod(pitch_steps, STEPS_PER_OCTAVE)
    step = _STEP_ORDER[step_in_octave]
    return Pitch(
        step=step,
        alteration=alteration_in_key(step=step, key_signature=key_signature),
        octave=octave,
    )


def alteration_in_key(*, step: Step, key_signature: KeySignature | None) -> int:
    """Return how a key signature alters a letter: 1 for a sharp, -1 for a flat, 0 for none.

    Args:
        step: The letter.
        key_signature: The key signature in force, or None for none.
    """
    if key_signature is None:
        return 0
    fifths = key_signature.fifths
    if fifths > 0:
        sharpened_steps = SHARPS_IN_KEY_ORDER[:fifths]
        return 1 if step in sharpened_steps else 0
    flattened_steps = FLATS_IN_KEY_ORDER[:-fifths]
    return -1 if step in flattened_steps else 0


def ledger_lines_outside_staff(position: int) -> int:
    """Return how many ledger lines a note at a staff position needs, above or below the staff.

    Args:
        position: A staff position, as returned by `staff_position`.

    Returns:
        0 for positions on the staff and in the spaces right next to it; for example 1 for
        middle C under a treble clef (position -2).
    """
    if position > TOP_LINE_POSITION:
        steps_above_staff = position - TOP_LINE_POSITION
        return steps_above_staff // STEPS_PER_LEDGER_LINE
    if position < BOTTOM_LINE_POSITION:
        steps_below_staff = BOTTOM_LINE_POSITION - position
        return steps_below_staff // STEPS_PER_LEDGER_LINE
    return 0


def _bottom_line_pitch(clef: Clef) -> Pitch:
    """The stored pitch on the bottom staff line of a clef.

    A treble clef with an 8 below sounds an octave lower than written, so its bottom line sounds
    E3 instead of E4.
    """
    match clef:
        case Clef.TREBLE:
            return Pitch(step=Step.E, alteration=0, octave=4)
        case Clef.BASS:
            return Pitch(step=Step.G, alteration=0, octave=2)
        case Clef.ALTO:
            return Pitch(step=Step.F, alteration=0, octave=3)
        case Clef.TENOR:
            return Pitch(step=Step.D, alteration=0, octave=3)
        case Clef.TREBLE_OCTAVE_DOWN:
            return Pitch(step=Step.E, alteration=0, octave=3)
        case _:
            assert_never(clef)


def _diatonic_steps_from_c0(pitch: Pitch) -> int:
    """Count letter-name steps from C0 up to the pitch, ignoring the alteration."""
    step_in_octave = _STEP_ORDER.index(pitch.step)
    return pitch.octave * STEPS_PER_OCTAVE + step_in_octave

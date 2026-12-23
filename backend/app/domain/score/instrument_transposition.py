"""Which transposition an instrument has in the key the sheet names, such as "Horn in F".

Octave instruments, such as the double bass, transpose without naming a key.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from app.domain.score.instrument import Instrument
from app.domain.score.transposition import Transposition


class InstrumentKey(StrEnum):
    """The key an instrument is in: the note that sounds when it reads a C."""

    C = "c"
    D = "d"
    E_FLAT = "e_flat"
    E = "e"
    F = "f"
    G = "g"
    A = "a"
    B_FLAT = "b_flat"


def _interval(diatonic_steps: int, semitones: int) -> Transposition:
    return Transposition(diatonic_steps=diatonic_steps, semitones=semitones)


_OCTAVE_UP = _interval(7, 12)
_OCTAVE_DOWN = _interval(-7, -12)
_FIFTH_DOWN = _interval(-4, -7)

_BY_KEY: Mapping[Instrument, Mapping[InstrumentKey, Transposition]] = MappingProxyType(
    {
        Instrument.CLARINET: {
            InstrumentKey.B_FLAT: _interval(-1, -2),
            InstrumentKey.A: _interval(-2, -3),
            InstrumentKey.D: _interval(1, 2),
            InstrumentKey.E_FLAT: _interval(2, 3),
        },
        Instrument.BASS_CLARINET: {
            InstrumentKey.B_FLAT: _interval(-8, -14),
            InstrumentKey.A: _interval(-9, -15),
        },
        Instrument.TRUMPET: {
            InstrumentKey.B_FLAT: _interval(-1, -2),
            InstrumentKey.A: _interval(-2, -3),
            InstrumentKey.D: _interval(1, 2),
            InstrumentKey.E_FLAT: _interval(2, 3),
            InstrumentKey.E: _interval(2, 4),
            InstrumentKey.F: _interval(3, 5),
            InstrumentKey.G: _interval(4, 7),
        },
        # A horn sounds below what it reads; in C by a whole octave.
        Instrument.HORN: {
            InstrumentKey.C: _OCTAVE_DOWN,
            InstrumentKey.B_FLAT: _interval(-1, -2),
            InstrumentKey.A: _interval(-2, -3),
            InstrumentKey.G: _interval(-3, -5),
            InstrumentKey.F: _FIFTH_DOWN,
            InstrumentKey.E: _interval(-5, -8),
            InstrumentKey.E_FLAT: _interval(-5, -9),
            InstrumentKey.D: _interval(-6, -10),
        },
        Instrument.FLUGELHORN: {InstrumentKey.B_FLAT: _interval(-1, -2)},
        # B flat is the tenor and E flat the alto saxophone.
        Instrument.SAXOPHONE: {
            InstrumentKey.B_FLAT: _interval(-8, -14),
            InstrumentKey.E_FLAT: _interval(-5, -9),
        },
    }
)

_WITHOUT_A_KEY: Mapping[Instrument, Transposition] = MappingProxyType(
    {
        Instrument.PICCOLO: _OCTAVE_UP,
        Instrument.ENGLISH_HORN: _FIFTH_DOWN,
        Instrument.CONTRABASSOON: _OCTAVE_DOWN,
        Instrument.GUITAR: _OCTAVE_DOWN,
        Instrument.DOUBLE_BASS: _OCTAVE_DOWN,
    }
)


def transposition_of_instrument(
    instrument: Instrument | None, *, key: InstrumentKey | None
) -> Transposition | None:
    """Return how an instrument's part transposes.

    Args:
        instrument: The instrument, if known.
        key: The key the sheet or the user names for it, if any.

    Returns:
        The interval from written to concert pitch, or None where the part sounds as written.
        A clarinet, trumpet, horn or saxophone without a key counts as that: the key can't be
        guessed.
    """
    if instrument is None:
        return None
    of_key = None if key is None else _BY_KEY.get(instrument, {}).get(key)
    return of_key or _WITHOUT_A_KEY.get(instrument)

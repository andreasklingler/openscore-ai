"""Which transposition an instrument has in the key the sheet names, such as "Horn in F".

Octave instruments, such as the double bass, transpose without naming a key.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)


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


_OCTAVE_UP = Transposition(diatonic_steps=7, semitones=12)
_OCTAVE_DOWN = Transposition(diatonic_steps=-7, semitones=-12)
_MAJOR_SECOND_UP = Transposition(diatonic_steps=1, semitones=2)
_MINOR_THIRD_UP = Transposition(diatonic_steps=2, semitones=3)
_MAJOR_THIRD_UP = Transposition(diatonic_steps=2, semitones=4)
_FOURTH_UP = Transposition(diatonic_steps=3, semitones=5)
_FIFTH_UP = Transposition(diatonic_steps=4, semitones=7)
_MAJOR_SECOND_DOWN = Transposition(diatonic_steps=-1, semitones=-2)
_MINOR_THIRD_DOWN = Transposition(diatonic_steps=-2, semitones=-3)
_FOURTH_DOWN = Transposition(diatonic_steps=-3, semitones=-5)
_FIFTH_DOWN = Transposition(diatonic_steps=-4, semitones=-7)
_MINOR_SIXTH_DOWN = Transposition(diatonic_steps=-5, semitones=-8)
_MAJOR_SIXTH_DOWN = Transposition(diatonic_steps=-5, semitones=-9)
_MINOR_SEVENTH_DOWN = Transposition(diatonic_steps=-6, semitones=-10)
_MAJOR_NINTH_DOWN = Transposition(diatonic_steps=-8, semitones=-14)
_MINOR_TENTH_DOWN = Transposition(diatonic_steps=-9, semitones=-15)

_BY_KEY: Mapping[Instrument, Mapping[InstrumentKey, Transposition]] = MappingProxyType(
    {
        Instrument.CLARINET: {
            InstrumentKey.B_FLAT: _MAJOR_SECOND_DOWN,
            InstrumentKey.A: _MINOR_THIRD_DOWN,
            InstrumentKey.D: _MAJOR_SECOND_UP,
            InstrumentKey.E_FLAT: _MINOR_THIRD_UP,
        },
        Instrument.BASS_CLARINET: {
            InstrumentKey.B_FLAT: _MAJOR_NINTH_DOWN,
            InstrumentKey.A: _MINOR_TENTH_DOWN,
        },
        Instrument.TRUMPET: {
            InstrumentKey.B_FLAT: _MAJOR_SECOND_DOWN,
            InstrumentKey.A: _MINOR_THIRD_DOWN,
            InstrumentKey.D: _MAJOR_SECOND_UP,
            InstrumentKey.E_FLAT: _MINOR_THIRD_UP,
            InstrumentKey.E: _MAJOR_THIRD_UP,
            InstrumentKey.F: _FOURTH_UP,
            InstrumentKey.G: _FIFTH_UP,
        },
        # A horn sounds below what it reads; in C by a whole octave.
        Instrument.HORN: {
            InstrumentKey.C: _OCTAVE_DOWN,
            InstrumentKey.B_FLAT: _MAJOR_SECOND_DOWN,
            InstrumentKey.A: _MINOR_THIRD_DOWN,
            InstrumentKey.G: _FOURTH_DOWN,
            InstrumentKey.F: _FIFTH_DOWN,
            InstrumentKey.E: _MINOR_SIXTH_DOWN,
            InstrumentKey.E_FLAT: _MAJOR_SIXTH_DOWN,
            InstrumentKey.D: _MINOR_SEVENTH_DOWN,
        },
        Instrument.FLUGELHORN: {InstrumentKey.B_FLAT: _MAJOR_SECOND_DOWN},
        # B flat is the tenor and E flat the alto saxophone; soprano and baritone are not told
        # apart, so theirs come out an octave off.
        Instrument.SAXOPHONE: {
            InstrumentKey.B_FLAT: _MAJOR_NINTH_DOWN,
            InstrumentKey.E_FLAT: _MAJOR_SIXTH_DOWN,
        },
    }
)

INSTRUMENTS_THAT_TRANSPOSE_BY_KEY = frozenset(_BY_KEY)
"""Without a key named for them, how these sound is not known."""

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
        An instrument that transposes by key sounds as written when no key is given: the key
        can't be guessed.
    """
    if instrument is None:
        return None
    of_key = None if key is None else _BY_KEY.get(instrument, {}).get(key)
    return of_key or _WITHOUT_A_KEY.get(instrument)

"""The sounding pitches each instrument can usually play.

The ranges are generous: they are only meant to catch a misread octave, clef or key of a
transposing instrument. Instruments without an entry, such as keyboards, percussion and
instruments of unknown kind, are not checked.
"""

from collections.abc import Mapping
from types import MappingProxyType

from app.domain.score.instrument import Instrument
from app.domain.score.pitch import Pitch, Step
from app.domain.score.voice_type import VoiceRange


def _range(*, lowest: str, highest: str) -> VoiceRange:
    return VoiceRange(lowest=_pitch(lowest), highest=_pitch(highest))


def _pitch(name: str) -> Pitch:
    """Read a pitch written as `Bb3`: letter, optional flat, octave."""
    alteration = -1 if name[1] == "b" else 0
    return Pitch(step=Step(name[0]), alteration=alteration, octave=int(name[-1]))


INSTRUMENT_RANGES: Mapping[Instrument, VoiceRange] = MappingProxyType(
    {
        Instrument.PICCOLO: _range(lowest="C5", highest="C8"),
        Instrument.FLUTE: _range(lowest="B3", highest="D7"),
        # Bass to sopranino recorder.
        Instrument.RECORDER: _range(lowest="F3", highest="G7"),
        Instrument.OBOE: _range(lowest="Bb3", highest="A6"),
        Instrument.ENGLISH_HORN: _range(lowest="E3", highest="C6"),
        Instrument.CLARINET: _range(lowest="C3", highest="C7"),
        Instrument.BASS_CLARINET: _range(lowest="Bb1", highest="G5"),
        Instrument.BASSOON: _range(lowest="Bb1", highest="E5"),
        Instrument.CONTRABASSOON: _range(lowest="Bb0", highest="C4"),
        # Baritone to soprano saxophone.
        Instrument.SAXOPHONE: _range(lowest="C2", highest="F6"),
        Instrument.HORN: _range(lowest="A1", highest="G5"),
        Instrument.TRUMPET: _range(lowest="E3", highest="E6"),
        Instrument.FLUGELHORN: _range(lowest="E3", highest="C6"),
        Instrument.TROMBONE: _range(lowest="A1", highest="F5"),
        Instrument.EUPHONIUM: _range(lowest="A1", highest="C5"),
        Instrument.TUBA: _range(lowest="C1", highest="G4"),
        Instrument.GUITAR: _range(lowest="E2", highest="B5"),
        Instrument.VIOLIN: _range(lowest="G3", highest="A7"),
        Instrument.VIOLA: _range(lowest="C3", highest="E6"),
        Instrument.CELLO: _range(lowest="C2", highest="C6"),
        Instrument.DOUBLE_BASS: _range(lowest="B0", highest="C5"),
    }
)

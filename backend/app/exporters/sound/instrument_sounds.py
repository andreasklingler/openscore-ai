"""What an export says about a part's instrument: its name and its General MIDI sound."""

from dataclasses import dataclass
from types import MappingProxyType

from app.domain.score.basics.instrument import (
    Instrument,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InstrumentSound:
    """How an instrument is written into an exported file.

    Attributes:
        instrument_name: The name written as the MusicXML `instrument-name`.
        general_midi_program: The General MIDI program, counted from 0, or None where General
            MIDI has none for the instrument, so the configured sound is used.
    """

    instrument_name: str
    general_midi_program: int | None


INSTRUMENT_SOUNDS = MappingProxyType(
    {
        Instrument.PICCOLO: InstrumentSound(instrument_name="Piccolo", general_midi_program=72),
        Instrument.FLUTE: InstrumentSound(instrument_name="Flute", general_midi_program=73),
        Instrument.RECORDER: InstrumentSound(instrument_name="Recorder", general_midi_program=74),
        Instrument.OBOE: InstrumentSound(instrument_name="Oboe", general_midi_program=68),
        Instrument.ENGLISH_HORN: InstrumentSound(
            instrument_name="English horn", general_midi_program=69
        ),
        Instrument.CLARINET: InstrumentSound(instrument_name="Clarinet", general_midi_program=71),
        # General MIDI has one clarinet and one bassoon; the larger ones share their sound.
        Instrument.BASS_CLARINET: InstrumentSound(
            instrument_name="Bass clarinet", general_midi_program=71
        ),
        Instrument.BASSOON: InstrumentSound(instrument_name="Bassoon", general_midi_program=70),
        Instrument.CONTRABASSOON: InstrumentSound(
            instrument_name="Contrabassoon", general_midi_program=70
        ),
        # The alto saxophone, the most common one.
        Instrument.SAXOPHONE: InstrumentSound(instrument_name="Saxophone", general_midi_program=65),
        Instrument.HORN: InstrumentSound(instrument_name="Horn", general_midi_program=60),
        Instrument.TRUMPET: InstrumentSound(instrument_name="Trumpet", general_midi_program=56),
        Instrument.FLUGELHORN: InstrumentSound(
            instrument_name="Flugelhorn", general_midi_program=56
        ),
        Instrument.TROMBONE: InstrumentSound(instrument_name="Trombone", general_midi_program=57),
        # General MIDI has no euphonium; the tuba is the closest.
        Instrument.EUPHONIUM: InstrumentSound(instrument_name="Euphonium", general_midi_program=58),
        Instrument.TUBA: InstrumentSound(instrument_name="Tuba", general_midi_program=58),
        Instrument.TIMPANI: InstrumentSound(instrument_name="Timpani", general_midi_program=47),
        # General MIDI drums are a channel, not a program, and our percussion notes are pitches.
        Instrument.PERCUSSION: InstrumentSound(
            instrument_name="Percussion", general_midi_program=None
        ),
        Instrument.HARP: InstrumentSound(instrument_name="Harp", general_midi_program=46),
        Instrument.GUITAR: InstrumentSound(instrument_name="Guitar", general_midi_program=24),
        Instrument.PIANO: InstrumentSound(instrument_name="Piano", general_midi_program=0),
        Instrument.HARPSICHORD: InstrumentSound(
            instrument_name="Harpsichord", general_midi_program=6
        ),
        # The church organ.
        Instrument.ORGAN: InstrumentSound(instrument_name="Organ", general_midi_program=19),
        # General MIDI's reed organ.
        Instrument.HARMONIUM: InstrumentSound(instrument_name="Harmonium", general_midi_program=20),
        Instrument.CELESTA: InstrumentSound(instrument_name="Celesta", general_midi_program=8),
        Instrument.ACCORDION: InstrumentSound(instrument_name="Accordion", general_midi_program=21),
        Instrument.VIOLIN: InstrumentSound(instrument_name="Violin", general_midi_program=40),
        Instrument.VIOLA: InstrumentSound(instrument_name="Viola", general_midi_program=41),
        Instrument.CELLO: InstrumentSound(instrument_name="Cello", general_midi_program=42),
        Instrument.DOUBLE_BASS: InstrumentSound(
            instrument_name="Double bass", general_midi_program=43
        ),
    }
)
"""Every instrument but `Instrument.OTHER`, of which neither a name nor a sound is known."""

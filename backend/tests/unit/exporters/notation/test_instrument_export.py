"""A part's instrument in the exported MusicXML and MIDI files."""

from dataclasses import dataclass, replace
from xml.etree import ElementTree

import pytest

from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.exporters.notation.music21_export import (
    midi_from_score,
    musicxml_from_score,
)
from app.exporters.sound.instrument_sounds import (
    INSTRUMENT_SOUNDS,
)
from app.exporters.sound.midi_settings import (
    MidiSettings,
)
from tests.unit.domain.sample_elements import sample_measure, sample_note
from tests.unit.exporters.music21_reader import read_back_midi, read_back_musicxml

CHOIR_PROGRAM = 52
SETTINGS = MidiSettings(tempo_in_quarter_notes_per_minute=100, general_midi_program=CHOIR_PROGRAM)


@dataclass(frozen=True, slots=True, kw_only=True)
class WrittenInstrument:
    """What a MusicXML `score-part` says about its instrument; program counted from 1."""

    part_name: str | None
    instrument_name: str | None
    midi_program: str | None


def written_instruments(musicxml: bytes) -> list[WrittenInstrument]:
    """Read the part list as XML: music21 guesses instruments from names when it reads back."""
    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    return [
        WrittenInstrument(
            part_name=score_part.findtext("part-name"),
            instrument_name=score_part.findtext("score-instrument/instrument-name"),
            midi_program=score_part.findtext("midi-instrument/midi-program"),
        )
        for score_part in root.iterfind("part-list/score-part")
    ]


def score_with_instrument(instrument: Instrument) -> Score:
    """A soprano part with its voice type and an "Orgel" part with the given instrument."""
    soprano = Part(
        element_id=element_id_from_text("P1"),
        name="Soprano",
        measures=(sample_measure(element_id="P1-pg1-m1", index=0),),
        voice_type=VoiceType.SOPRANO,
    )
    organ = Part(
        element_id=element_id_from_text("P2"),
        name="Orgel",
        measures=(sample_measure(element_id="P2-pg1-m1", index=0),),
        instrument=instrument,
    )
    return Score(parts=(soprano, organ))


def test_musicxml_names_the_instrument_and_its_program_only_for_instrument_parts() -> None:
    musicxml = musicxml_from_score(score_with_instrument(Instrument.ORGAN))

    assert written_instruments(musicxml) == [
        WrittenInstrument(part_name="Soprano", instrument_name=None, midi_program=None),
        WrittenInstrument(part_name="Orgel", instrument_name="Organ", midi_program="20"),
    ]
    assert [part.name for part in read_back_musicxml(musicxml).parts] == ["Soprano", "Orgel"]


def test_midi_plays_an_instrument_part_with_its_sound_and_a_voice_with_the_configured_one() -> None:
    midi_bytes = midi_from_score(score=score_with_instrument(Instrument.ORGAN), settings=SETTINGS)

    read_back = read_back_midi(midi_bytes)
    # music21 writes each program change twice; keep their order, track by track.
    assert tuple(dict.fromkeys(read_back.midi_programs)) == (CHOIR_PROGRAM, 19)
    assert read_back.track_names == ("Soprano", "Orgel")


def test_midi_plays_every_voice_line_of_an_instrument_part_with_its_sound() -> None:
    _soprano, organ = score_with_instrument(Instrument.ORGAN).parts
    measure = organ.measures[0]
    second_voice = Voice(voice_number=2, events=(sample_note("P2-pg1-m1-v2-e1"),))
    two_voice_measure = replace(measure, voices=(*measure.voices, second_voice))
    two_voice_organ = replace(organ, measures=(two_voice_measure,))

    midi_bytes = midi_from_score(score=Score(parts=(two_voice_organ,)), settings=SETTINGS)

    read_back = read_back_midi(midi_bytes)
    assert read_back.track_names == ("Orgel, voice 1", "Orgel, voice 2")
    assert set(read_back.midi_programs) == {19}


@pytest.mark.parametrize("instrument", [Instrument.PERCUSSION, Instrument.OTHER])
def test_midi_keeps_the_configured_sound_for_an_instrument_without_a_program(
    instrument: Instrument,
) -> None:
    midi_bytes = midi_from_score(score=score_with_instrument(instrument), settings=SETTINGS)

    assert set(read_back_midi(midi_bytes).midi_programs) == {CHOIR_PROGRAM}


def test_musicxml_names_percussion_and_says_nothing_about_another_instrument() -> None:
    percussion = musicxml_from_score(score_with_instrument(Instrument.PERCUSSION))
    other = musicxml_from_score(score_with_instrument(Instrument.OTHER))

    assert written_instruments(percussion)[1] == WrittenInstrument(
        part_name="Orgel", instrument_name="Percussion", midi_program=None
    )
    assert written_instruments(other)[1] == WrittenInstrument(
        part_name="Orgel", instrument_name=None, midi_program=None
    )


def test_every_instrument_but_other_has_a_name_and_sound() -> None:
    assert set(INSTRUMENT_SOUNDS) == set(Instrument) - {Instrument.OTHER}

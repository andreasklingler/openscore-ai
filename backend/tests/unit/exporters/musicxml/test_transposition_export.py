from dataclasses import replace
from xml.etree import ElementTree

import pytest

from app.domain.score.basics.instrument import Instrument
from app.domain.score.instruments.transposition import Transposition
from app.domain.score.model.score import Score
from app.exporters.musicxml.music21_export import midi_from_score, musicxml_from_score
from app.exporters.sound.midi_settings import MidiSettings
from app.storage.formats.stored_score import stored_score_from_json
from app.storage.formats.stored_score_conversion import stored_score_from_score
from app.storage.formats.stored_score_loading import score_from_stored_score
from tests.support.sample_scores import score_with_voice_and_instrument
from tests.unit.exporters.music21_reader import read_back_midi

B_FLAT_DOWN = Transposition(diatonic_steps=-1, semitones=-2)


def transposing_score(*, instrument: Instrument | None = Instrument.CLARINET) -> Score:
    score = score_with_voice_and_instrument()
    last_part = replace(
        score.parts[-1], voice_type=None, instrument=instrument, transposition=B_FLAT_DOWN
    )
    return replace(score, parts=(*score.parts[:-1], last_part))


def written_transposes(musicxml: bytes) -> list[tuple[str | None, str | None]]:
    root = ElementTree.fromstring(musicxml)  # noqa: S314 - our own exporter's output
    return [
        (element.findtext("diatonic"), element.findtext("chromatic"))
        for element in root.iter("transpose")
    ]


@pytest.mark.parametrize("instrument", [Instrument.CLARINET, Instrument.OTHER, None])
def test_musicxml_names_the_transposition_of_a_part(instrument: Instrument | None) -> None:
    musicxml = musicxml_from_score(transposing_score(instrument=instrument))

    assert written_transposes(musicxml) == [("-1", "-2")]


def test_musicxml_keeps_the_written_pitches() -> None:
    transposed = transposing_score()
    part = replace(transposed.parts[-1], transposition=None)
    untransposed = replace(transposed, parts=(*transposed.parts[:-1], part))

    def pitches(score: Score) -> list[str]:
        root = ElementTree.fromstring(musicxml_from_score(score))  # noqa: S314 - our own output
        return [ElementTree.tostring(pitch).strip().decode() for pitch in root.iter("pitch")]

    assert pitches(transposed) == pitches(untransposed)


def test_midi_has_the_concert_pitches() -> None:
    settings = MidiSettings(tempo_in_quarter_notes_per_minute=100, general_midi_program=0)

    midi = midi_from_score(score=transposing_score(), settings=settings)

    # The written F#4 of the soprano and of the clarinet, which sounds as E4.
    pitch_names = [notes[0].pitch_name for notes in read_back_midi(midi).notes_per_track]
    assert pitch_names == ["F#4", "E4"]


def test_the_transposition_is_stored_with_the_score() -> None:
    score = transposing_score()

    json_text = stored_score_from_score(score).model_dump_json()

    assert score_from_stored_score(stored_score_from_json(json_text)) == score


def test_a_part_that_does_not_transpose_is_stored_without_the_field() -> None:
    json_text = stored_score_from_score(score_with_voice_and_instrument()).model_dump_json()

    assert "transposition" not in json_text

from collections.abc import Iterator
from contextlib import suppress
from dataclasses import replace
from xml.etree import ElementTree

import pytest

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    Clef,
    StaffClef,
)
from app.domain.score.instruments.transposition import (
    ALLOWED_DIATONIC_STEPS,
    Transposition,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.exporters.notation.music21_export import (
    midi_from_score,
    musicxml_from_score,
)
from app.exporters.sound.midi_settings import (
    MidiSettings,
)
from app.exporters.sound.sounding_notes import (
    sounding_voice_lines,
)
from app.storage.formats.stored_score import (
    stored_score_from_json,
)
from app.storage.formats.stored_score_conversion import (
    score_from_stored_score,
    stored_score_from_score,
)
from tests.support.sample_scores import score_with_voice_and_instrument
from tests.unit.exporters.music21_reader import read_back_midi

B_FLAT_DOWN = Transposition(diatonic_steps=-1, semitones=-2)


def transposing_score(*, instrument: Instrument | None = Instrument.CLARINET) -> Score:
    score = score_with_voice_and_instrument()
    last_part = replace(
        score.parts[-1], voice_type=None, instrument=instrument, transposition=B_FLAT_DOWN
    )
    return replace(score, parts=(*score.parts[:-1], last_part))


def every_accepted_transposition() -> Iterator[Transposition]:
    for diatonic_steps in ALLOWED_DIATONIC_STEPS:
        for semitones in range(-24, 25):
            with suppress(InvalidDomainValueError):
                yield Transposition(diatonic_steps=diatonic_steps, semitones=semitones)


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


def test_playback_has_the_concert_pitches() -> None:
    part = transposing_score().parts[-1]
    written = replace(part, transposition=None)

    sounding_pitches = [note.pitch for note in sounding_voice_lines(part)[0].notes]
    written_pitches = [note.pitch for note in sounding_voice_lines(written)[0].notes]

    assert written_pitches[0] == Pitch(step=Step.F, alteration=1, octave=4)
    assert sounding_pitches[0] == Pitch(step=Step.E, alteration=0, octave=4)


def test_midi_has_the_concert_pitches() -> None:
    settings = MidiSettings(tempo_in_quarter_notes_per_minute=100, general_midi_program=0)

    midi = midi_from_score(score=transposing_score(), settings=settings)

    # The written F#4 of the soprano and of the clarinet, which sounds as E4.
    pitch_names = [notes[0].pitch_name for notes in read_back_midi(midi).notes_per_track]
    assert pitch_names == ["F#4", "E4"]


@pytest.mark.parametrize("transposition", list(every_accepted_transposition()), ids=str)
def test_musicxml_numbers_add_up_to_the_stored_transposition(
    transposition: Transposition,
) -> None:
    part = replace(transposing_score().parts[-1], transposition=transposition)

    root = ElementTree.fromstring(  # noqa: S314 - our own exporter's output
        musicxml_from_score(Score(parts=(part,)))
    )

    [element] = root.iter("transpose")
    octaves = int(element.findtext("octave-change", default="0"))
    assert int(element.findtext("diatonic", default="0")) + 7 * octaves == (
        transposition.diatonic_steps
    )
    assert int(element.findtext("chromatic", default="0")) + 12 * octaves == (
        transposition.semitones
    )


def test_a_part_over_two_staves_names_its_transposition_once() -> None:
    part = transposing_score().parts[-1]
    first, second = part.measures
    lower_staff = StaffClef(staff_number=2, clef=Clef.BASS)
    two_staves = replace(first, printed_clefs=(*first.printed_clefs, lower_staff))
    transposed = replace(part, measures=(two_staves, second))

    musicxml = musicxml_from_score(Score(parts=(transposed,)))

    assert written_transposes(musicxml) == [("-1", "-2")]


def test_the_transposition_is_stored_with_the_score() -> None:
    score = transposing_score()

    json_text = stored_score_from_score(score).model_dump_json()

    assert score_from_stored_score(stored_score_from_json(json_text)) == score


def test_a_part_that_does_not_transpose_is_stored_without_the_field() -> None:
    json_text = stored_score_from_score(score_with_voice_and_instrument()).model_dump_json()

    assert "transposition" not in json_text

from dataclasses import replace

from app.domain.score.measure import Voice
from app.exporters.midi_tracks import midi_tracks_of_part
from tests.unit.exporters.score_builders import C4, G4, measure_of, note_of, score_of


def test_track_of_a_part_with_one_voice_has_the_part_name() -> None:
    measure = measure_of(index=0, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4),))
    soprano = score_of((measure,)).parts[0]

    tracks = midi_tracks_of_part(soprano)

    assert [track.name for track in tracks] == ["Soprano"]


def test_tracks_of_a_part_with_two_voices_are_numbered() -> None:
    upper_voice = Voice(voice_number=1, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),))
    lower_voice = Voice(voice_number=2, events=(note_of(element_id="P1-pg1-m1-v2-e1", pitch=C4),))
    measure = replace(measure_of(index=0, events=()), voices=(upper_voice, lower_voice))
    soprano = score_of((measure,)).parts[0]

    tracks = midi_tracks_of_part(soprano)

    assert [track.name for track in tracks] == ["Soprano, voice 1", "Soprano, voice 2"]
    assert [track.notes[0].pitch for track in tracks] == [G4, C4]

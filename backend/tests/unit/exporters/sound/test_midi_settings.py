from app.core.config import AppSettings
from app.exporters.sound.midi_settings import MidiSettings, midi_settings_from_app_settings


def test_midi_settings_come_from_app_settings() -> None:
    app_settings = AppSettings(midi_tempo=72, midi_program=40)

    midi_settings = midi_settings_from_app_settings(app_settings)

    assert midi_settings == MidiSettings(
        tempo_in_quarter_notes_per_minute=72, general_midi_program=40
    )

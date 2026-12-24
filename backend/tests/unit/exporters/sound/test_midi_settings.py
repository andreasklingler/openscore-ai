from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import (
    AppSettings,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.exporters.sound.midi_settings import (
    MidiSettings,
    midi_settings_from_app_settings,
)


def test_midi_settings_come_from_app_settings() -> None:
    app_settings = AppSettings(midi_tempo=72, midi_program=40)

    midi_settings = midi_settings_from_app_settings(app_settings)

    assert midi_settings == MidiSettings(
        tempo_in_quarter_notes_per_minute=72, general_midi_program=40
    )


def test_default_midi_settings_are_100_quarter_notes_per_minute_on_piano(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # An empty working directory and no MIDI variables, so a local `.env` cannot leak in.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENSCORE_MIDI_TEMPO", raising=False)
    monkeypatch.delenv("OPENSCORE_MIDI_PROGRAM", raising=False)

    midi_settings = midi_settings_from_app_settings(AppSettings())

    assert midi_settings == MidiSettings(
        tempo_in_quarter_notes_per_minute=100, general_midi_program=0
    )


def test_midi_settings_reject_a_tempo_of_zero() -> None:
    with pytest.raises(InvalidDomainValueError):
        MidiSettings(tempo_in_quarter_notes_per_minute=0, general_midi_program=0)


def test_midi_settings_reject_a_program_outside_general_midi() -> None:
    with pytest.raises(InvalidDomainValueError):
        MidiSettings(tempo_in_quarter_notes_per_minute=100, general_midi_program=128)


def test_app_settings_reject_a_midi_program_outside_general_midi(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENSCORE_MIDI_PROGRAM", "128")

    with pytest.raises(ValidationError):
        AppSettings()

"""How exported MIDI files sound: their tempo and instrument."""

from dataclasses import dataclass

from app.core.config import (
    HIGHEST_MIDI_PROGRAM,
    AppSettings,
)
from app.domain.shared.validation import (
    require_at_least,
    require_int_in_range,
)

MINIMUM_TEMPO = 1
ALLOWED_MIDI_PROGRAMS = range(HIGHEST_MIDI_PROGRAM + 1)


@dataclass(frozen=True, slots=True, kw_only=True)
class MidiSettings:
    """Tempo and sound of an exported MIDI file.

    Attributes:
        tempo_in_quarter_notes_per_minute: The tempo of the whole file.
        general_midi_program: The General MIDI sound of every part without an instrument of its
            own, 0 to 127 (0 is a piano).
    """

    tempo_in_quarter_notes_per_minute: int
    general_midi_program: int

    def __post_init__(self) -> None:
        """Check that the tempo is positive and the program is a General MIDI program."""
        require_at_least(
            field_name="tempo_in_quarter_notes_per_minute",
            value=self.tempo_in_quarter_notes_per_minute,
            minimum=MINIMUM_TEMPO,
        )
        require_int_in_range(
            field_name="general_midi_program",
            value=self.general_midi_program,
            allowed_values=ALLOWED_MIDI_PROGRAMS,
        )


def midi_settings_from_app_settings(settings: AppSettings) -> MidiSettings:
    """Take the MIDI settings out of the app configuration.

    Args:
        settings: The app configuration, already validated.

    Returns:
        The tempo and sound for MIDI export.
    """
    return MidiSettings(
        tempo_in_quarter_notes_per_minute=settings.midi_tempo,
        general_midi_program=settings.midi_program,
    )

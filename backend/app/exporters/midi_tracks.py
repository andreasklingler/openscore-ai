"""The tracks of an exported MIDI file: one per voice line, named after its part.

A track per voice line lets a singer mute or solo one voice, also where a part has several.
"""

from dataclasses import dataclass

from app.domain.score.score import Part
from app.exporters.sounding_notes import SoundingNote, sounding_voice_lines


@dataclass(frozen=True, slots=True, kw_only=True)
class MidiTrack:
    """One track of a MIDI file.

    Attributes:
        name: The track name shown by MIDI players.
        notes: The notes in time order.
    """

    name: str
    notes: tuple[SoundingNote, ...]


def midi_tracks_of_part(part: Part) -> tuple[MidiTrack, ...]:
    """Return the MIDI tracks of a part, one per voice line.

    Args:
        part: The part to read.

    Returns:
        The tracks ordered by voice number. A single one has the part's name; several are named
        `<part name>, voice <voice number>`.
    """
    voice_lines = sounding_voice_lines(part)
    if len(voice_lines) == 1:
        return (MidiTrack(name=part.name, notes=voice_lines[0].notes),)
    return tuple(
        MidiTrack(name=f"{part.name}, voice {voice_line.voice_number}", notes=voice_line.notes)
        for voice_line in voice_lines
    )

"""The tracks of an exported MIDI file: one per voice line, named after its part.

A track per voice line lets a singer mute or solo one voice, also where a part has several.
"""

from dataclasses import dataclass
from fractions import Fraction

from app.domain.score.basics.instrument import Instrument
from app.domain.score.model.score import Part
from app.exporters.sound.sounding_notes import SoundingNote, sounding_voice_lines

PERCUSSION_CHANNEL = 10
"""General MIDI plays drums on this channel, whatever sound a track asks for."""

MELODIC_CHANNELS = tuple(channel for channel in range(1, 17) if channel != PERCUSSION_CHANNEL)
"""The MIDI channels a voice line can use, counted from 1."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MidiTrack:
    """One track of a MIDI file.

    Attributes:
        name: The track name shown by MIDI players.
        notes: The notes in time order.
        instrument: The instrument of the track's part, or None for a voice or an unknown part.
    """

    name: str
    notes: tuple[SoundingNote, ...]
    instrument: Instrument | None = None


def midi_tracks_of_part(
    part: Part, *, measure_order: tuple[int, ...] = (), measure_lengths: tuple[Fraction, ...] = ()
) -> tuple[MidiTrack, ...]:
    """Return the MIDI tracks of a part, one per voice line.

    Args:
        part: The part to read.
        measure_order: The order the measures are played in, empty for the written order.
        measure_lengths: The length of each measure shared by all parts, empty for the part's own.

    Returns:
        The tracks ordered by voice number. A single one has the part's name; several are named
        `<part name>, voice <voice number>`.
    """
    voice_lines = sounding_voice_lines(
        part, measure_order=measure_order, measure_lengths=measure_lengths
    )
    if len(voice_lines) == 1:
        only_track = MidiTrack(
            name=part.name, notes=voice_lines[0].notes, instrument=part.instrument
        )
        return (only_track,)
    return tuple(
        MidiTrack(
            name=f"{part.name}, voice {voice_line.voice_number}",
            notes=voice_line.notes,
            instrument=part.instrument,
        )
        for voice_line in voice_lines
    )


def channel_of_track(track_index: int) -> int:
    """Return the MIDI channel of a track, a different one for each of the first 15 tracks.

    On a shared channel, the end of a note in one part would also end the same pitch in another.

    Args:
        track_index: The position among the voice line tracks, counted from 0. The leading tempo
            track does not count.

    Returns:
        The channel, 1 to 16 without the percussion channel. From the 16th track on, the
        channels repeat.
    """
    return MELODIC_CHANNELS[track_index % len(MELODIC_CHANNELS)]

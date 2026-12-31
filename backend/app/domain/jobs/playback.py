"""What a score sounds like: its notes in time and the measures played."""

from dataclasses import dataclass
from fractions import Fraction

from app.domain.score.basics.element_id import ElementId


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayedNote:
    """One note as it sounds.

    Attributes:
        element_ids: The written notes that sound as this one: several for tied notes.
        start: When it starts, in whole notes from the start of the piece.
        length: How long it sounds, in whole notes.
        midi_pitch: The concert pitch as a MIDI note number; 60 is middle C.
        velocity: How loud it starts, as a MIDI velocity.
    """

    element_ids: tuple[ElementId, ...]
    start: Fraction
    length: Fraction
    midi_pitch: int
    velocity: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayedLine:
    """The notes of one voice line of a part."""

    part_id: ElementId
    part_name: str
    voice_number: int
    notes: tuple[PlayedNote, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayedMeasure:
    """One playing of a measure; a repeated measure is played, and listed, twice.

    Attributes:
        measure_index: Which written measure, counted from 0.
        start: When this playing starts, in whole notes from the start of the piece.
        length: How long it lasts, in whole notes.
    """

    measure_index: int
    start: Fraction
    length: Fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class Playback:
    """A piece as it is played.

    Attributes:
        measure_element_ids: For each written measure, the notes and rests of every part in it,
            so that a tied note or a rest can be found in its own measure.
    """

    quarter_notes_per_minute: int
    lines: tuple[PlayedLine, ...]
    measures: tuple[PlayedMeasure, ...]
    measure_element_ids: tuple[tuple[ElementId, ...], ...]

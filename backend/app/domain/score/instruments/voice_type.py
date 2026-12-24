"""Choir voice types, recognised from a part's name, and the usual sounding range of each.

Part names come from the labels printed on the sheet, in English or German, written out or
abbreviated: `Soprano`, `Sopran`, `S.`, `Alto 2`, `Alt`, `Tenor I`, `Bass`, `Baß`. A name that
names no voice type (e.g. `Melody`, `Part 1`, `Bariton`) has none.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from app.domain.score.basics.pitch import (
    Pitch,
    Step,
    semitones_above_c0,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
)


class VoiceType(StrEnum):
    """The four choir voice types."""

    SOPRANO = "soprano"
    ALTO = "alto"
    TENOR = "tenor"
    BASS = "bass"


_VOICE_TYPES_BY_NAME_WORD: dict[str, VoiceType] = {
    "soprano": VoiceType.SOPRANO,
    "sopran": VoiceType.SOPRANO,
    "sopr": VoiceType.SOPRANO,
    "sop": VoiceType.SOPRANO,
    "s": VoiceType.SOPRANO,
    "alto": VoiceType.ALTO,
    "alt": VoiceType.ALTO,
    "a": VoiceType.ALTO,
    "tenor": VoiceType.TENOR,
    "ten": VoiceType.TENOR,
    "t": VoiceType.TENOR,
    "bass": VoiceType.BASS,
    "baß": VoiceType.BASS,
    "basso": VoiceType.BASS,
    "bas": VoiceType.BASS,
    "b": VoiceType.BASS,
}
"""The first word of a part name, lower case and without a trailing dot, per voice type."""


def voice_type_from_part_name(part_name: str) -> VoiceType | None:
    """Recognise the voice type a part name stands for, from its first word.

    Numbers after the voice word (`Soprano 2`, `Tenor I`) are ignored. The first word alone
    decides, so `Bass clarinet` would count as a bass; callers use the name only for a part whose
    `voice_type` and `instrument` are both unknown.

    Args:
        part_name: The part name, e.g. `Sopran` or `T.`.

    Returns:
        The voice type, or None when the name names none.
    """
    words = part_name.split()
    if not words:
        return None
    first_word = words[0].lower().removesuffix(".")
    return _VOICE_TYPES_BY_NAME_WORD.get(first_word)


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceLineType:
    """The voice type that sings one voice line of a part shared by several voices, e.g. S/A.

    Attributes:
        voice_number: The voice line within the part, counted from 1.
        voice_type: Who sings that voice line.
    """

    voice_number: int
    voice_type: VoiceType

    def __post_init__(self) -> None:
        """Check that the voice number counts from 1."""
        require_at_least(field_name="voice_number", value=self.voice_number, minimum=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class VoiceRange:
    """The sounding pitches a voice usually sings, both ends included.

    Attributes:
        lowest: The lowest usual pitch.
        highest: The highest usual pitch, not lower than `lowest`.
    """

    lowest: Pitch
    highest: Pitch

    def __post_init__(self) -> None:
        """Check that the range is not upside down."""
        if semitones_above_c0(self.highest) < semitones_above_c0(self.lowest):
            message = f"highest must not be below lowest, got {self.lowest} to {self.highest}"
            raise InvalidDomainValueError(message)

    def is_below(self, pitch: Pitch) -> bool:
        """Tell whether a pitch is lower than the range's lowest pitch.

        Args:
            pitch: The sounding pitch.

        Returns:
            Whether the pitch lies below the range.
        """
        return semitones_above_c0(pitch) < semitones_above_c0(self.lowest)

    def is_above(self, pitch: Pitch) -> bool:
        """Tell whether a pitch is higher than the range's highest pitch.

        Args:
            pitch: The sounding pitch.

        Returns:
            Whether the pitch lies above the range.
        """
        return semitones_above_c0(pitch) > semitones_above_c0(self.highest)


def _natural(*, step: Step, octave: int) -> Pitch:
    return Pitch(step=step, alteration=0, octave=octave)


USUAL_VOICE_RANGES: Mapping[VoiceType, VoiceRange] = MappingProxyType(
    {
        VoiceType.SOPRANO: VoiceRange(
            lowest=_natural(step=Step.G, octave=3), highest=_natural(step=Step.C, octave=6)
        ),
        VoiceType.ALTO: VoiceRange(
            lowest=_natural(step=Step.D, octave=3), highest=_natural(step=Step.F, octave=5)
        ),
        VoiceType.TENOR: VoiceRange(
            lowest=_natural(step=Step.A, octave=2), highest=_natural(step=Step.C, octave=5)
        ),
        VoiceType.BASS: VoiceRange(
            lowest=_natural(step=Step.C, octave=2), highest=_natural(step=Step.F, octave=4)
        ),
    }
)
"""Sounding ranges per voice type. They widen the common choir ranges (soprano C4 to A5, alto
F3 to D5, tenor C3 to A4, bass E2 to E4) by a few semitones, so only notes a choir part would
hardly ever write are flagged. First guesses, to be tuned on the evaluation set."""

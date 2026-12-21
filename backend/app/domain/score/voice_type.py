"""Choir voice types, recognised from a part's name, and the usual sounding range of each.

Part names come from the labels printed on the sheet, in English or German, written out or
abbreviated: `Soprano`, `Sopran`, `S.`, `Alto 2`, `Alt`, `Tenor I`, `Bass`, `Baß`. A name that
names no voice type (e.g. `Melody`, `Part 1`, `Bariton`) has none.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.pitch import Pitch, Step
from app.domain.validation import InvalidDomainValueError


class VoiceType(StrEnum):
    """The four choir voice types."""

    SOPRANO = "soprano"
    ALTO = "alto"
    TENOR = "tenor"
    BASS = "bass"


_VOICE_TYPES_BY_NAME_WORD: dict[str, VoiceType] = {
    "soprano": VoiceType.SOPRANO,
    "sopran": VoiceType.SOPRANO,
    "s": VoiceType.SOPRANO,
    "alto": VoiceType.ALTO,
    "alt": VoiceType.ALTO,
    "a": VoiceType.ALTO,
    "tenor": VoiceType.TENOR,
    "t": VoiceType.TENOR,
    "bass": VoiceType.BASS,
    "baß": VoiceType.BASS,
    "basso": VoiceType.BASS,
    "b": VoiceType.BASS,
}
"""The first word of a part name, lower case and without a trailing dot, per voice type."""

_SEMITONES_ABOVE_C: dict[Step, int] = {
    Step.C: 0,
    Step.D: 2,
    Step.E: 4,
    Step.F: 5,
    Step.G: 7,
    Step.A: 9,
    Step.B: 11,
}
SEMITONES_PER_OCTAVE = 12


def voice_type_from_part_name(part_name: str) -> VoiceType | None:
    """Recognise the voice type a part name stands for, from its first word.

    Numbers after the voice word (`Soprano 2`, `Tenor I`) are ignored. The first word alone
    decides, so `Bass clarinet` would count as a bass; v2 reads choir scores only.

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


def semitones_above_c0(pitch: Pitch) -> int:
    """Count the semitones from C0 up to a pitch, so pitches can be compared by height.

    Args:
        pitch: The sounding pitch.

    Returns:
        Semitones above C0; Cb4 counts as B3 and B#3 as C4.
    """
    octave_semitones = pitch.octave * SEMITONES_PER_OCTAVE
    step_semitones = _SEMITONES_ABOVE_C[pitch.step]
    return octave_semitones + step_semitones + pitch.alteration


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


USUAL_VOICE_RANGES: dict[VoiceType, VoiceRange] = {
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
"""Sounding ranges per voice type: the usual choir range plus a margin of two to four
semitones on each side, so only notes a choir part would hardly ever write are flagged.
First guesses, to be tuned on the evaluation set."""

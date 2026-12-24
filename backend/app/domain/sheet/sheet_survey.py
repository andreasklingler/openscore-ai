"""The sheet survey: what is on a sheet, found with a first look before the music is read.

It describes one page: the metadata printed on it, who sings or plays each staff of its first
system, and which kinds of notation it shows. See docs/spec/modules/survey.md.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.signatures import (
    FIRST_STAFF_NUMBER,
    Clef,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_counted_from_one,
    require_fraction_of_one,
    require_int_in_range,
)
from app.domain.sheet.pages import (
    PageMetadata,
)

ALLOWED_PERFORMERS_PER_STAFF = range(1, 3)
"""A staff holds one performer, or two that share it, such as soprano and alto."""

FIRST_BRACE_GROUP_NUMBER = 1
"""The brace groups of a system are counted from 1."""


class PerformerKind(StrEnum):
    """Whether a staff is sung or played."""

    VOICE = "voice"
    INSTRUMENT = "instrument"
    UNKNOWN = "unknown"


class LyricsLanguage(StrEnum):
    """The language of the words written to the notes."""

    GERMAN = "german"
    LATIN = "latin"
    ENGLISH = "english"
    ITALIAN = "italian"
    FRENCH = "french"
    OTHER = "other"


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyPerformer:
    """Who sings or plays a staff, or one of the two who share it.

    Attributes:
        performer_kind: Whether it is a voice or an instrument, if that is known.
        voice_type: The choir voice; only for a voice, and `None` for a voice that is none of
            the four, such as a baritone.
        instrument: The instrument; set exactly when the performer is an instrument.
    """

    performer_kind: PerformerKind
    voice_type: VoiceType | None = None
    instrument: Instrument | None = None

    def __post_init__(self) -> None:
        """Check that voice type and instrument fit the performer kind."""
        is_voice = self.performer_kind is PerformerKind.VOICE
        if self.voice_type is not None and not is_voice:
            message = f"voice_type must not be set for performer kind {self.performer_kind}"
            raise InvalidDomainValueError(message)
        is_instrument = self.performer_kind is PerformerKind.INSTRUMENT
        has_instrument = self.instrument is not None
        if has_instrument != is_instrument:
            message = (
                "instrument must be set exactly for performer kind instrument, "
                f"got {self.instrument} for {self.performer_kind}"
            )
            raise InvalidDomainValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyStaff:
    """One staff of the surveyed system.

    Attributes:
        staff_number: The staff's place in the system, counted from 1 from the top.
        printed_label: The name printed at the staff's start, e.g. `Sopran Alt`, if any.
        performers: Who sings or plays the staff: one, or two on a shared staff with the upper
            voice first.
        brace_group: The number of the curly brace joining this staff with others: a keyboard
            part, or voice staves in handwritten choir scores. `None` for a staff without one.
        is_pedal: Whether this is the pedal staff of an organ; it is in the organ's brace group.
        clef: The clef at the start of the staff; `None` when it is missing, unclear or none
            of the clefs we know.
        confidence: How sure the AI is about the performers, 0 to 1. Low when guessed without
            a label.
    """

    staff_number: int
    printed_label: str | None = None
    performers: tuple[SurveyPerformer, ...]
    brace_group: int | None = None
    is_pedal: bool = False
    clef: Clef | None = None
    confidence: float

    def __post_init__(self) -> None:
        """Check the numbers, the performer count, the pedal's group and the confidence."""
        require_at_least(
            field_name="staff_number", value=self.staff_number, minimum=FIRST_STAFF_NUMBER
        )
        require_int_in_range(
            field_name="number of performers",
            value=len(self.performers),
            allowed_values=ALLOWED_PERFORMERS_PER_STAFF,
        )
        if self.brace_group is not None:
            require_at_least(
                field_name="brace_group",
                value=self.brace_group,
                minimum=FIRST_BRACE_GROUP_NUMBER,
            )
        if self.is_pedal and self.brace_group is None:
            message = f"pedal staff {self.staff_number} must be in a brace group"
            raise InvalidDomainValueError(message)
        require_fraction_of_one(field_name="confidence", value=self.confidence)


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyFeatures:
    """Which kinds of notation the page shows beyond plain notes and rests.

    Attributes:
        has_lyrics: Whether words are written to the notes.
        has_dynamics: Whether there are dynamics, such as `p`, `ff` or hairpins.
        has_two_voices_on_a_staff: Whether any staff holds two voices with their own rhythms
            or stem directions.
        has_chords: Whether any voice holds several note heads on one stem.
        lyrics_language: The language most of the words are in; `None` without lyrics or when
            it can't be told.
    """

    has_lyrics: bool
    has_dynamics: bool
    has_two_voices_on_a_staff: bool
    has_chords: bool
    lyrics_language: LyricsLanguage | None

    def __post_init__(self) -> None:
        """Check that a lyrics language comes with lyrics."""
        if self.lyrics_language is not None and not self.has_lyrics:
            message = f"lyrics_language {self.lyrics_language} must not be set without lyrics"
            raise InvalidDomainValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetSurvey:
    """What the survey found on the surveyed page.

    Attributes:
        metadata: Title, composer and date printed on the page.
        staves: The staves of the page's first system from top to bottom, numbered 1, 2, ...
            Empty for a page without staves.
        features: The kinds of notation the page shows.
    """

    metadata: PageMetadata
    staves: tuple[SurveyStaff, ...]
    features: SurveyFeatures

    def __post_init__(self) -> None:
        """Check the staff numbering and that the staves of each brace group are neighbours."""
        staff_numbers = [staff.staff_number for staff in self.staves]
        require_counted_from_one(field_name="staff numbers", numbers=staff_numbers)
        brace_groups = [staff.brace_group for staff in self.staves]
        require_adjacent_brace_groups(brace_groups=brace_groups)


def require_adjacent_brace_groups(*, brace_groups: Sequence[int | None]) -> None:
    """Require that the staves of each brace group follow each other without a gap.

    Args:
        brace_groups: The brace group of every staff, from the top staff to the bottom one.

    Raises:
        InvalidDomainValueError: If another staff stands between two staves of one group.
    """
    groups_seen: set[int] = set()
    group_above: int | None = None
    for brace_group in brace_groups:
        continues_group_above = brace_group == group_above
        if brace_group is not None and not continues_group_above:
            if brace_group in groups_seen:
                message = f"the staves of brace group {brace_group} must follow each other"
                raise InvalidDomainValueError(message)
            groups_seen.add(brace_group)
        group_above = brace_group

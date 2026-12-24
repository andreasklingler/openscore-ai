"""What the user confirmed about a sheet before it is read: its staves, metadata and lyrics.

The confirm step pre-fills it from the sheet survey. See "Reading choice" in
docs/spec/modules/survey.md. Pure domain code.
"""

from dataclasses import dataclass
from itertools import pairwise

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
    require_counted_from_one,
    require_int_in_range,
    require_not_empty,
)
from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.sheet_survey import (
    ALLOWED_PERFORMERS_PER_STAFF,
    LyricsLanguage,
)
from app.domain.sheet.staff_layout_choice import (
    StaffSharing,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PerformerChoice:
    """Who sings or plays a staff, or one of the two who share it, as the user confirmed it.

    A `SheetDescription` also uses it for what the survey guessed.

    Attributes:
        name: The part name, e.g. `Soprano` or `Horn 1`.
        voice_type: The choir voice, if it is one.
        instrument: The instrument, if it is one.
        instrument_key: The key of a transposing instrument, if the sheet or the user names one.
    """

    name: str
    voice_type: VoiceType | None = None
    instrument: Instrument | None = None
    instrument_key: InstrumentKey | None = None

    def __post_init__(self) -> None:
        """Check the name, voice or instrument, and that only an instrument has a key."""
        require_not_empty(field_name="performer name", values=self.name.strip())
        if self.voice_type is not None and self.instrument is not None:
            message = "a performer has a voice type or an instrument, not both"
            raise InvalidDomainValueError(message)
        if self.instrument_key is not None and self.instrument is None:
            message = "only an instrument has a key"
            raise InvalidDomainValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadingStaffChoice:
    """What the user chose for one staff of the sheet's first system.

    Attributes:
        staff_number: The staff in its system, counted from 1 from the top.
        performers: One, or two on a shared staff with the upper voice first.
        sharing: Whether two performers become two parts or one; None means two parts.
        is_skipped: Whether the staff is left out of the score.
        is_joined_to_staff_above: Whether one player reads this staff together with the one
            above it, as one part (a piano, an organ with its pedals). False keeps them apart;
            None when the user was not asked, so a brace and a printed label decide.
    """

    staff_number: int
    performers: tuple[PerformerChoice, ...]
    sharing: StaffSharing | None = None
    is_skipped: bool = False
    is_joined_to_staff_above: bool | None = None

    def __post_init__(self) -> None:
        """Check the staff number and the performer count."""
        require_at_least(field_name="staff_number", value=self.staff_number, minimum=1)
        require_int_in_range(
            field_name="number of performers",
            value=len(self.performers),
            allowed_values=ALLOWED_PERFORMERS_PER_STAFF,
        )
        if self.is_joined_to_staff_above and self.staff_number == 1:
            message = "the top staff has no staff above to be joined to"
            raise InvalidDomainValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadingChoice:
    """The user's confirmed answers about a sheet.

    Attributes:
        staves: Every staff of the first system from the top, numbered 1, 2, ...; at least one
            is not skipped.
        metadata: Title, composer and date as the score shall have them; None leaves it empty.
        lyrics_language: The language of the words, if the sheet has any and it is known.
    """

    staves: tuple[ReadingStaffChoice, ...]
    metadata: PageMetadata
    lyrics_language: LyricsLanguage | None = None

    def __post_init__(self) -> None:
        """Check the staff numbering and that something is left to read."""
        require_counted_from_one(
            field_name="chosen staff numbers",
            numbers=[staff.staff_number for staff in self.staves],
        )
        for above, below in pairwise(self.staves):
            is_one_instrument = below.is_joined_to_staff_above
            if is_one_instrument and max(len(above.performers), len(below.performers)) > 1:
                message = f"staff {below.staff_number} cannot be joined: a staff has two parts"
                raise InvalidDomainValueError(message)
        if all(staff.is_skipped for staff in self.staves):
            message = "a reading choice must keep at least one staff"
            raise InvalidDomainValueError(message)

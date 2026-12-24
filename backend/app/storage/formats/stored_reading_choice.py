"""A reading choice as it is stored for its job: Pydantic models and conversions.

The JSON carries its own `format_version`, which follows the same rules as the stored score's
(see `app.storage.formats.stored_score`).
"""

from typing import Final, Literal

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.instrument_transposition import (
    InstrumentKey,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.sheet.pages import (
    PageMetadata,
)
from app.domain.sheet.reading_choice import (
    PerformerChoice,
    ReadingChoice,
    ReadingStaffChoice,
)
from app.domain.sheet.sheet_survey import (
    LyricsLanguage,
)
from app.domain.sheet.staff_layout_choice import (
    StaffSharing,
)
from app.storage.formats.stored_score import (
    StoredModel,
)

CURRENT_READING_CHOICE_FORMAT_VERSION: Final = 1


class StoredPerformerChoice(StoredModel):
    """A stored `PerformerChoice`."""

    name: str
    voice_type: VoiceType | None
    instrument: Instrument | None
    instrument_key: InstrumentKey | None = None
    """Missing in choices stored before transposing instruments."""


class StoredReadingStaffChoice(StoredModel):
    """A stored `ReadingStaffChoice`."""

    staff_number: int
    performers: tuple[StoredPerformerChoice, ...]
    sharing: StaffSharing | None
    is_skipped: bool
    is_joined_to_staff_above: bool | None = None
    """Missing in choices stored before staves could be joined."""


class StoredReadingChoice(StoredModel):
    """A stored `ReadingChoice`."""

    format_version: Literal[1]
    staves: tuple[StoredReadingStaffChoice, ...]
    title: str | None
    composer: str | None
    date_text: str | None
    lyrics_language: LyricsLanguage | None


def stored_json_from_reading_choice(choice: ReadingChoice) -> str:
    """Write the choice as the JSON that is stored."""
    stored = StoredReadingChoice(
        format_version=CURRENT_READING_CHOICE_FORMAT_VERSION,
        staves=tuple(_stored_staff(staff) for staff in choice.staves),
        title=choice.metadata.title,
        composer=choice.metadata.composer,
        date_text=choice.metadata.date_text,
        lyrics_language=choice.lyrics_language,
    )
    return stored.model_dump_json()


def reading_choice_from_stored_json(stored_json: str) -> ReadingChoice:
    """Read a stored choice, validated because data from the database is boundary data."""
    stored = StoredReadingChoice.model_validate_json(stored_json)
    return ReadingChoice(
        staves=tuple(_staff(staff) for staff in stored.staves),
        metadata=PageMetadata(
            title=stored.title, composer=stored.composer, date_text=stored.date_text
        ),
        lyrics_language=stored.lyrics_language,
    )


def _stored_staff(staff: ReadingStaffChoice) -> StoredReadingStaffChoice:
    return StoredReadingStaffChoice(
        staff_number=staff.staff_number,
        performers=tuple(
            StoredPerformerChoice(
                name=performer.name,
                voice_type=performer.voice_type,
                instrument=performer.instrument,
                instrument_key=performer.instrument_key,
            )
            for performer in staff.performers
        ),
        sharing=staff.sharing,
        is_skipped=staff.is_skipped,
        is_joined_to_staff_above=staff.is_joined_to_staff_above,
    )


def _staff(stored: StoredReadingStaffChoice) -> ReadingStaffChoice:
    return ReadingStaffChoice(
        staff_number=stored.staff_number,
        performers=tuple(
            PerformerChoice(
                name=performer.name,
                voice_type=performer.voice_type,
                instrument=performer.instrument,
                instrument_key=performer.instrument_key,
            )
            for performer in stored.performers
        ),
        sharing=stored.sharing,
        is_skipped=stored.is_skipped,
        is_joined_to_staff_above=stored.is_joined_to_staff_above,
    )

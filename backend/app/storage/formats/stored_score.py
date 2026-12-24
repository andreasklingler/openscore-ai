"""The score as it is stored in the database: the Pydantic models of its JSON.

Inside the app a score is the frozen dataclasses of `app.domain.score`. In the database it is
the JSON of `StoredScore`, read back through Pydantic because data from the database is
boundary data. The conversions to and from the domain score are in
`app.storage.formats.stored_score_conversion`.

The JSON carries its own `format_version`, because Alembic migrates tables, not JSON contents.
Rules for changing the format:

- A new optional field with a default (lyrics, directions) keeps the format version: old JSON
  still reads. The field is left out of the JSON while it holds its default (`exclude_if`), so
  scores that do not use it are stored exactly as before.
- Any other change raises `CURRENT_SCORE_FORMAT_VERSION`. An old format that is also valid in
  the new one stays in `READABLE_SCORE_FORMAT_VERSIONS`; any other old format needs a named
  upgrade function, called by `stored_score_from_json`.

Format 2 added chords and the provenance origin `implied_by_layout`, so format 1 JSON is valid
format 2 JSON and reads without an upgrade.
"""

from typing import Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.signatures import Clef
from app.domain.score.instruments.voice_type import VoiceType
from app.domain.score.marks.closing_bar_line import ClosingBarLine
from app.domain.score.marks.directions import Dynamic
from app.domain.score.marks.jumps import JumpInstruction
from app.domain.score.marks.spanners import SpannerEndKind, SpannerKind
from app.storage.formats.stored_elements import (
    StoredChord,
    StoredModel,
    StoredNote,
    StoredProvenance,
    StoredRest,
    is_empty,
    is_none,
)

CURRENT_SCORE_FORMAT_VERSION: Final = 2
"""The format that `stored_score_from_score` writes."""

READABLE_SCORE_FORMAT_VERSIONS: Final = (1, CURRENT_SCORE_FORMAT_VERSION)
"""The formats that `stored_score_from_json` reads."""

type ReadableScoreFormatVersion = Literal[1, 2]
"""`READABLE_SCORE_FORMAT_VERSIONS` as a type: change both together."""


class UnsupportedScoreFormatError(ValueError):
    """Stored score JSON has a format version this code cannot read.

    A plain `ValueError`: it means a bug or a missing upgrade function, not a user error.
    """


type StoredEvent = Annotated[StoredNote | StoredRest | StoredChord, Field(discriminator="kind")]


class StoredVoice(StoredModel):
    """A stored `Voice`."""

    voice_number: int
    staff_number: int
    events: tuple[StoredEvent, ...]
    events_as_read: tuple[StoredEvent, ...] | None = Field(default=None, exclude_if=is_none)


class StoredTimeSignature(StoredModel):
    """A stored `TimeSignature`."""

    beats: int
    beat_unit: int


class StoredKeySignature(StoredModel):
    """A stored `KeySignature`."""

    fifths: int


class StoredStaffClef(StoredModel):
    """A stored `StaffClef`."""

    staff_number: int
    clef: Clef


class StoredDirectionPlace(StoredModel):
    """A stored `DirectionPlace`; the offset is a fraction of a whole note."""

    offset_numerator: int
    offset_denominator: int = Field(ge=1)
    staff_number: int


class StoredDynamicMark(StoredModel):
    """A stored `DynamicMark`."""

    kind: Literal["dynamic"] = "dynamic"
    place: StoredDirectionPlace
    dynamic: Dynamic


class StoredWordsMark(StoredModel):
    """A stored `WordsMark`."""

    kind: Literal["words"] = "words"
    place: StoredDirectionPlace
    text: str


class StoredRehearsalMark(StoredModel):
    """A stored `RehearsalMark`."""

    kind: Literal["rehearsal"] = "rehearsal"
    place: StoredDirectionPlace
    text: str


class StoredClefChange(StoredModel):
    """A stored `ClefChange`."""

    kind: Literal["clef_change"] = "clef_change"
    place: StoredDirectionPlace
    clef: Clef


type StoredDirection = Annotated[
    StoredDynamicMark | StoredWordsMark | StoredRehearsalMark | StoredClefChange,
    Field(discriminator="kind"),
]


class StoredSpanner(StoredModel):
    """A stored `Spanner`."""

    kind: SpannerKind
    start_element_id: str
    end_element_id: str


class StoredRepeatMarks(StoredModel):
    """A stored `RepeatMarks`."""

    starts_repeat: bool
    ends_repeat: bool
    ending_numbers: tuple[int, ...]


class StoredJumpMarks(StoredModel):
    """A stored `JumpMarks`."""

    has_segno: bool
    starts_coda: bool
    leaves_for_coda: bool
    ends_at_fine: bool
    jump: JumpInstruction | None


class StoredMeasure(StoredModel):
    """A stored `Measure`."""

    element_id: str
    index: int
    printed_number: str | None
    printed_time_signature: StoredTimeSignature | None
    printed_key_signature: StoredKeySignature | None
    printed_clefs: tuple[StoredStaffClef, ...]
    voices: tuple[StoredVoice, ...]
    directions: tuple[StoredDirection, ...] = Field(default=(), exclude_if=is_empty)
    repeat_marks: StoredRepeatMarks | None = Field(default=None, exclude_if=is_none)
    closing_bar_line: ClosingBarLine | None = Field(default=None, exclude_if=is_none)
    jump_marks: StoredJumpMarks | None = Field(default=None, exclude_if=is_none)
    provenance: StoredProvenance


class StoredTransposition(StoredModel):
    """A stored `Transposition`."""

    diatonic_steps: int
    semitones: int


class StoredVoiceLineType(StoredModel):
    """A stored `VoiceLineType`."""

    voice_number: int
    voice_type: VoiceType


class StoredUnpairedSpannerEnd(StoredModel):
    """A stored `UnpairedSpannerEnd`."""

    element_id: str
    kind: SpannerEndKind


class StoredPart(StoredModel):
    """A stored `Part`.

    `voice_type` and `instrument` came with v2, `voice_line_types` and `shares_staff_with` with
    v3, `spanners` and `unpaired_spanner_ends` with v4, `transposition` with v7 (format version
    kept): left out while `None` or empty.
    """

    element_id: str
    name: str
    voice_type: VoiceType | None = Field(default=None, exclude_if=is_none)
    instrument: Instrument | None = Field(default=None, exclude_if=is_none)
    transposition: StoredTransposition | None = Field(default=None, exclude_if=is_none)
    voice_line_types: tuple[StoredVoiceLineType, ...] = Field(default=(), exclude_if=is_empty)
    shares_staff_with: str | None = Field(default=None, exclude_if=is_none)
    measures: tuple[StoredMeasure, ...]
    spanners: tuple[StoredSpanner, ...] = Field(default=(), exclude_if=is_empty)
    unpaired_spanner_ends: tuple[StoredUnpairedSpannerEnd, ...] = Field(
        default=(), exclude_if=is_empty
    )


class StoredScore(StoredModel):
    """A whole `Score` as stored in the `score_versions` table.

    Attributes:
        format_version: The stored format, one of `READABLE_SCORE_FORMAT_VERSIONS`; new JSON
            has `CURRENT_SCORE_FORMAT_VERSION`.
        title: The title, if known.
        composer: The composer, if known.
        date_text: The date as written, if known; came with v2, left out of the JSON while
            `None`.
        parts: The parts in order.
    """

    format_version: ReadableScoreFormatVersion
    title: str | None
    composer: str | None
    date_text: str | None = Field(default=None, exclude_if=is_none)
    parts: tuple[StoredPart, ...]


class _StoredScoreFormat(BaseModel):
    """Only the format version of stored score JSON, read before the rest of it."""

    model_config = ConfigDict(frozen=True, strict=True, extra="ignore")

    format_version: int


def stored_score_from_json(json_text: str) -> StoredScore:
    """Read stored score JSON, checking its format version first.

    Args:
        json_text: The JSON from the `score_versions` table.

    Returns:
        The validated stored score.

    Raises:
        UnsupportedScoreFormatError: If the format is not in `READABLE_SCORE_FORMAT_VERSIONS`.
        pydantic.ValidationError: If the JSON does not match `StoredScore`.
    """
    stored_format = _StoredScoreFormat.model_validate_json(json_text)
    if stored_format.format_version not in READABLE_SCORE_FORMAT_VERSIONS:
        message = (
            f"stored score format {stored_format.format_version} is not supported, "
            f"expected one of {READABLE_SCORE_FORMAT_VERSIONS}"
        )
        raise UnsupportedScoreFormatError(message)
    return StoredScore.model_validate_json(json_text)

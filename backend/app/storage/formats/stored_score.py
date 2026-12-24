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

from app.domain.score.basics.duration import (
    NoteValue,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.pitch import (
    Step,
)
from app.domain.score.basics.provenance import (
    MAIN_SOURCE_NUMBER,
    ProvenanceOrigin,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.marks.directions import (
    Dynamic,
)
from app.domain.score.marks.jumps import (
    JumpInstruction,
)
from app.domain.score.marks.lyrics import (
    Syllabic,
)
from app.domain.score.marks.spanners import (
    SpannerEndKind,
    SpannerKind,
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


def _is_false(value: object) -> bool:
    return value is False


def _is_none(value: object) -> bool:
    """Whether a new optional field holds its default `None`, so the JSON leaves it out."""
    return value is None


def _is_empty(value: tuple[object, ...]) -> bool:
    """Whether a new list field is empty, its default, so the JSON leaves it out."""
    return not value


def _is_read_origin(value: object) -> bool:
    """Whether a provenance origin holds its default `read`, so the JSON leaves it out."""
    return value == ProvenanceOrigin.READ


def _is_main_source(value: object) -> bool:
    """Whether a provenance names the full score as its source, so the JSON leaves it out."""
    return value == MAIN_SOURCE_NUMBER


class StoredModel(BaseModel):
    """Base of the stored models: immutable, strict, and no unknown fields."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class StoredPitch(StoredModel):
    """A stored `Pitch`."""

    step: Step
    alteration: int
    octave: int


class StoredTupletRatio(StoredModel):
    """A stored `TupletRatio`."""

    actual_notes: int
    normal_notes: int


class StoredDuration(StoredModel):
    """A stored `Duration`."""

    note_value: NoteValue
    dots: int
    tuplet: StoredTupletRatio | None = Field(default=None, exclude_if=_is_none)


class StoredBoundingBox(StoredModel):
    """A stored `BoundingBox`."""

    x0: float
    y0: float
    x1: float
    y1: float


class StoredNoteReading(StoredModel):
    """A stored `NoteReading`."""

    kind: Literal["note"] = "note"
    pitch: StoredPitch
    duration: StoredDuration
    tied_to_next: bool


class StoredRestReading(StoredModel):
    """A stored `RestReading`."""

    kind: Literal["rest"] = "rest"
    duration: StoredDuration
    is_full_measure: bool


type StoredEventReading = Annotated[
    StoredNoteReading | StoredRestReading, Field(discriminator="kind")
]


class StoredAlternativeReading(StoredModel):
    """A stored `AlternativeReading`."""

    reading: StoredEventReading
    confidence: float


class StoredProvenance(StoredModel):
    """A stored `Provenance`.

    `system_number` and `origin` came with v2, `source_number` with part sheets (format version
    kept): each is left out while default.
    """

    page_number: int
    bounding_box: StoredBoundingBox
    confidence: float
    alternative_readings: tuple[StoredAlternativeReading, ...]
    system_number: int | None = Field(default=None, exclude_if=_is_none)
    origin: ProvenanceOrigin = Field(default=ProvenanceOrigin.READ, exclude_if=_is_read_origin)
    source_number: int = Field(default=MAIN_SOURCE_NUMBER, exclude_if=_is_main_source)


class StoredLyric(StoredModel):
    """A stored `Lyric`."""

    verse_number: int
    text: str
    syllabic: Syllabic


class StoredNote(StoredModel):
    """A stored `Note`."""

    kind: Literal["note"] = "note"
    element_id: str
    pitch: StoredPitch
    duration: StoredDuration
    tied_to_next: bool
    articulations: tuple[Articulation, ...] = Field(default=(), exclude_if=_is_empty)
    lyrics: tuple[StoredLyric, ...] = Field(default=(), exclude_if=_is_empty)
    provenance: StoredProvenance


class StoredRest(StoredModel):
    """A stored `Rest`."""

    kind: Literal["rest"] = "rest"
    element_id: str
    duration: StoredDuration
    is_full_measure: bool
    has_fermata: bool = Field(default=False, exclude_if=_is_false)
    provenance: StoredProvenance


class StoredChord(StoredModel):
    """A stored `Chord`."""

    kind: Literal["chord"] = "chord"
    notes: tuple[StoredNote, ...]


type StoredEvent = Annotated[StoredNote | StoredRest | StoredChord, Field(discriminator="kind")]


class StoredVoice(StoredModel):
    """A stored `Voice`."""

    voice_number: int
    staff_number: int
    events: tuple[StoredEvent, ...]
    events_as_read: tuple[StoredEvent, ...] | None = Field(default=None, exclude_if=_is_none)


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
    directions: tuple[StoredDirection, ...] = Field(default=(), exclude_if=_is_empty)
    repeat_marks: StoredRepeatMarks | None = Field(default=None, exclude_if=_is_none)
    closing_bar_line: ClosingBarLine | None = Field(default=None, exclude_if=_is_none)
    jump_marks: StoredJumpMarks | None = Field(default=None, exclude_if=_is_none)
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
    voice_type: VoiceType | None = Field(default=None, exclude_if=_is_none)
    instrument: Instrument | None = Field(default=None, exclude_if=_is_none)
    transposition: StoredTransposition | None = Field(default=None, exclude_if=_is_none)
    voice_line_types: tuple[StoredVoiceLineType, ...] = Field(default=(), exclude_if=_is_empty)
    shares_staff_with: str | None = Field(default=None, exclude_if=_is_none)
    measures: tuple[StoredMeasure, ...]
    spanners: tuple[StoredSpanner, ...] = Field(default=(), exclude_if=_is_empty)
    unpaired_spanner_ends: tuple[StoredUnpairedSpannerEnd, ...] = Field(
        default=(), exclude_if=_is_empty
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
    date_text: str | None = Field(default=None, exclude_if=_is_none)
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

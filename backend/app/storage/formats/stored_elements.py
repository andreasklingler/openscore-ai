"""The stored JSON models of notes, rests and chords and of where they were read."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.score.basics.duration import NoteValue
from app.domain.score.basics.pitch import Step
from app.domain.score.basics.provenance import MAIN_SOURCE_NUMBER, ProvenanceOrigin
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.lyrics import Syllabic


def _is_false(value: object) -> bool:
    return value is False


def is_none(value: object) -> bool:
    """Whether a new optional field holds its default `None`, so the JSON leaves it out."""
    return value is None


def is_empty(value: tuple[object, ...]) -> bool:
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
    tuplet: StoredTupletRatio | None = Field(default=None, exclude_if=is_none)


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
    system_number: int | None = Field(default=None, exclude_if=is_none)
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
    articulations: tuple[Articulation, ...] = Field(default=(), exclude_if=is_empty)
    lyrics: tuple[StoredLyric, ...] = Field(default=(), exclude_if=is_empty)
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

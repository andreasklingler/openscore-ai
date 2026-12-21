"""What the AI returns for one page: compact JSON, validated by Pydantic.

See the output schema in docs/spec/modules/transcription.md. The JSON schema sent to the
provider is generated from these models, so it must stay compatible with OpenAI's strict
structured output: every object forbids extra properties, every field is required (optional
values are nullable instead of having a default), and unions are plain `anyOf` with a `kind`
field, not a discriminated `oneOf`.

Class docstrings and field descriptions end up in the JSON schema the model reads.
"""

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.score.duration import ALLOWED_DOTS, NoteValue
from app.domain.score.signatures import ALLOWED_FIFTHS, MINIMUM_BEATS, Clef
from app.llm.client import JsonSchema

PAGE_TRANSCRIPTION_SCHEMA_VERSION = 2
"""Version of this schema. Attached when storing, part of the stored-result key, never asked
from the AI. Any change to the models below needs a new version. Schema version 3
(`multi_staff_output_schema.py`) reuses `MeasureOutput` and what it holds, so a change to those
needs a new version of both."""

PAGE_TRANSCRIPTION_SCHEMA_NAME = "page_transcription"
"""The name the provider shows for the schema."""

PITCH_TEXT_PATTERN = re.compile(r"^([A-G])(##|#|bb|b)?([0-9])$")
"""A sounding pitch like `F#4` or `Bb3`: letter, optional accidental, octave 0 to 9.

Groups: 1 the letter, 2 the accidental (if any), 3 the octave. No named groups: the pattern is
also sent in the JSON schema, and JSON schema regexes don't know Python's `(?P<name>...)`."""

type BeatUnit = Literal[1, 2, 4, 8, 16, 32, 64]
"""The lower number of a time signature; the same values as `ALLOWED_BEAT_UNITS`."""

Confidence = Annotated[float, Field(ge=0, le=1, description="How sure you are, 0 to 1.")]
PageCoordinate = Annotated[float, Field(ge=0, le=1)]

MINIMUM_MULTI_MEASURE_REST_COUNT = 2
"""A multi-measure rest stands for at least two measures; one measure is a plain measure."""

MAXIMUM_MULTI_MEASURE_REST_COUNT = 99
"""More is almost surely a misread bar or rehearsal number, which would add dozens of measures."""

MultiMeasureRestCount = Annotated[
    int,
    Field(
        ge=MINIMUM_MULTI_MEASURE_REST_COUNT,
        le=MAXIMUM_MULTI_MEASURE_REST_COUNT,
        description="How many measures the multi-measure rest stands for, as its number says.",
    ),
]
DotCount = Annotated[int, Field(ge=ALLOWED_DOTS[0], le=ALLOWED_DOTS[-1])]
PitchText = Annotated[
    str,
    Field(
        pattern=PITCH_TEXT_PATTERN.pattern,
        description="Sounding pitch like F#4 or Bb3, with key signature and accidentals applied.",
    ),
]


class OutputModel(BaseModel):
    """Base of all output models: immutable and strict about unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class BoundingBoxOutput(OutputModel):
    """A rectangle on the page, relative to the page: (0, 0) top left, (1, 1) bottom right."""

    x0: PageCoordinate
    y0: PageCoordinate
    x1: PageCoordinate
    y1: PageCoordinate

    @model_validator(mode="after")
    def _check_corners_are_ordered(self) -> Self:
        """Reject boxes without a positive width and height."""
        if self.x0 >= self.x1:
            message = "x0 must be left of x1"
            raise ValueError(message)
        if self.y0 >= self.y1:
            message = "y0 must be above y1"
            raise ValueError(message)
        return self


class TimeSignatureOutput(OutputModel):
    """A printed time signature: 3/4 is beats 3, beat_unit 4."""

    beats: int = Field(ge=MINIMUM_BEATS)
    beat_unit: BeatUnit


class KeySignatureOutput(OutputModel):
    """A printed key signature: sharps positive, flats negative."""

    fifths: int = Field(ge=ALLOWED_FIFTHS[0], le=ALLOWED_FIFTHS[-1])


class NoteAlternativeOutput(OutputModel):
    """Another reading of the event: as this note."""

    kind: Literal["note"]
    pitch: PitchText
    note_value: NoteValue
    dots: DotCount
    tied_to_next: bool
    confidence: Confidence


class RestAlternativeOutput(OutputModel):
    """Another reading of the event: as this rest."""

    kind: Literal["rest"]
    note_value: NoteValue
    dots: DotCount
    is_full_measure: bool
    confidence: Confidence


type AlternativeOutput = NoteAlternativeOutput | RestAlternativeOutput


class NoteOutput(OutputModel):
    """A note, as best guess, with other readings where unsure."""

    kind: Literal["note"]
    pitch: PitchText
    note_value: NoteValue
    dots: DotCount
    tied_to_next: bool
    box: BoundingBoxOutput
    confidence: Confidence
    alternatives: tuple[AlternativeOutput, ...]


class RestOutput(OutputModel):
    """A rest, as best guess, with other readings where unsure."""

    kind: Literal["rest"]
    note_value: NoteValue
    dots: DotCount
    is_full_measure: bool
    box: BoundingBoxOutput
    confidence: Confidence
    alternatives: tuple[AlternativeOutput, ...]


type EventOutput = NoteOutput | RestOutput


class MeasureOutput(OutputModel):
    """One measure. Signatures and clef only where printed in this measure, otherwise null.

    A multi-measure rest (a thick bar with a number like 3) is one measure here, with one
    full-measure rest and `multi_measure_rest_count` set to its number. Null for other measures.
    """

    printed_number: str | None
    time_signature: TimeSignatureOutput | None
    key_signature: KeySignatureOutput | None
    clef: Clef | None
    multi_measure_rest_count: MultiMeasureRestCount | None
    box: BoundingBoxOutput
    confidence: Confidence
    events: tuple[EventOutput, ...]

    @model_validator(mode="after")
    def _check_multi_measure_rest_holds_one_full_measure_rest(self) -> Self:
        """Reject a multi-measure rest with other events, which would be copied N times."""
        if self.multi_measure_rest_count is None:
            return self
        match self.events:
            case (RestOutput(is_full_measure=True),):
                return self
            case _:
                message = "a multi-measure rest must hold exactly one full-measure rest"
                raise ValueError(message)


class PageTranscriptionOutput(OutputModel):
    """All measures on the page in reading order: top system first, left to right."""

    measures: tuple[MeasureOutput, ...]


def page_transcription_json_schema() -> JsonSchema:
    """Return the JSON schema of `PageTranscriptionOutput`, as sent to the provider."""
    # Pydantic types the schema as `dict[str, Any]`, but it only emits JSON values.
    return PageTranscriptionOutput.model_json_schema()

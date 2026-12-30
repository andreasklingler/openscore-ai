"""What a note, a rest or the signs of a bar say, as the API takes and gives it."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.score.basics.duration import (
    ALLOWED_DOTS,
    ALLOWED_TUPLET_NOTE_COUNTS,
    Duration,
    NoteValue,
    TupletRatio,
)
from app.domain.score.basics.pitch import ALLOWED_ALTERATIONS, ALLOWED_OCTAVES, Pitch, Step
from app.domain.score.basics.provenance import EventReading, NoteReading, RestReading
from app.domain.score.basics.signatures import ALLOWED_BEAT_UNITS, MINIMUM_BEATS, TimeSignature
from app.domain.score.marks.repeats import ALLOWED_ENDING_NUMBERS, RepeatMarks

ELEMENT_ID_MAX_LENGTH = 100
MAXIMUM_BEATS = 64


class StrictModel(BaseModel):
    """A part of a note: unknown fields are refused."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", json_schema_serialization_defaults_required=True
    )


class PitchModel(StrictModel):
    """A written pitch."""

    step: Step
    alteration: int = Field(ge=ALLOWED_ALTERATIONS[0], le=ALLOWED_ALTERATIONS[-1])
    octave: int = Field(ge=ALLOWED_OCTAVES[0], le=ALLOWED_OCTAVES[-1])


class TupletModel(StrictModel):
    """How many notes are played in the time of how many."""

    actual_notes: int = Field(ge=ALLOWED_TUPLET_NOTE_COUNTS[0], le=ALLOWED_TUPLET_NOTE_COUNTS[-1])
    normal_notes: int = Field(ge=ALLOWED_TUPLET_NOTE_COUNTS[0], le=ALLOWED_TUPLET_NOTE_COUNTS[-1])


class DurationModel(StrictModel):
    """A written duration."""

    note_value: NoteValue
    dots: int = Field(ge=ALLOWED_DOTS[0], le=ALLOWED_DOTS[-1])
    tuplet: TupletModel | None = None


class NoteReadingModel(StrictModel):
    """What a note says."""

    kind: Literal["note"]
    pitch: PitchModel
    duration: DurationModel
    tied_to_next: bool


class RestReadingModel(StrictModel):
    """What a rest says."""

    kind: Literal["rest"]
    duration: DurationModel
    is_full_measure: bool


type ReadingModel = NoteReadingModel | RestReadingModel


def _duration_of(request: DurationModel) -> Duration:
    tuplet = None
    if request.tuplet is not None:
        tuplet = TupletRatio(
            actual_notes=request.tuplet.actual_notes, normal_notes=request.tuplet.normal_notes
        )
    return Duration(note_value=request.note_value, dots=request.dots, tuplet=tuplet)


def reading_of_model(request: ReadingModel) -> EventReading:
    """The reading the request asks for."""
    match request:
        case NoteReadingModel():
            pitch = Pitch(
                step=request.pitch.step,
                alteration=request.pitch.alteration,
                octave=request.pitch.octave,
            )
            return NoteReading(
                pitch=pitch,
                duration=_duration_of(request.duration),
                tied_to_next=request.tied_to_next,
            )
        case RestReadingModel():
            return RestReading(
                duration=_duration_of(request.duration),
                is_full_measure=request.is_full_measure,
            )


class RepeatMarksModel(StrictModel):
    """The repeat signs at the bar lines of a bar, and the ending bracket over it."""

    starts_repeat: bool
    ends_repeat: bool
    ending_numbers: list[
        Annotated[int, Field(ge=ALLOWED_ENDING_NUMBERS[0], le=ALLOWED_ENDING_NUMBERS[-1])]
    ]

    @field_validator("ending_numbers")
    @classmethod
    def each_ending_once(cls, numbers: list[int]) -> list[int]:
        """Refuse an ending number given twice."""
        if len(set(numbers)) != len(numbers):
            message = "An ending number can only be given once."
            raise ValueError(message)
        return numbers


class TimeSignatureModel(StrictModel):
    """A time signature such as 3/4."""

    beats: int = Field(ge=MINIMUM_BEATS)
    beat_unit: int

    @field_validator("beat_unit")
    @classmethod
    def beat_unit_names_a_note(cls, beat_unit: int) -> int:
        """Refuse a lower number that names no note value."""
        if beat_unit not in ALLOWED_BEAT_UNITS:
            message = "The lower number must be 1, 2, 4, 8, 16, 32 or 64."
            raise ValueError(message)
        return beat_unit


class NewTimeSignatureModel(TimeSignatureModel):
    """A time signature the user sets. What was read from a sheet has no upper limit."""

    beats: int = Field(ge=MINIMUM_BEATS, le=MAXIMUM_BEATS)


def time_signature_of_model(model: TimeSignatureModel) -> TimeSignature:
    """The time signature the request names."""
    return TimeSignature(beats=model.beats, beat_unit=model.beat_unit)


def time_signature_model(time_signature: TimeSignature) -> TimeSignatureModel:
    """The time signature as the API writes it."""
    return TimeSignatureModel(beats=time_signature.beats, beat_unit=time_signature.beat_unit)


def repeat_marks_of_model(model: RepeatMarksModel) -> RepeatMarks:
    """The repeat signs the request names."""
    return RepeatMarks(
        starts_repeat=model.starts_repeat,
        ends_repeat=model.ends_repeat,
        ending_numbers=tuple(sorted(model.ending_numbers)),
    )


def repeat_marks_model(marks: RepeatMarks) -> RepeatMarksModel:
    """The repeat signs as the API writes them."""
    return RepeatMarksModel(
        starts_repeat=marks.starts_repeat,
        ends_repeat=marks.ends_repeat,
        ending_numbers=list(marks.ending_numbers),
    )


def _duration_model(duration: Duration) -> DurationModel:
    tuplet = None
    if duration.tuplet is not None:
        tuplet = TupletModel(
            actual_notes=duration.tuplet.actual_notes, normal_notes=duration.tuplet.normal_notes
        )
    return DurationModel(note_value=duration.note_value, dots=duration.dots, tuplet=tuplet)


def reading_model(reading: EventReading) -> ReadingModel:
    """The reading as the API writes it."""
    match reading:
        case NoteReading():
            pitch = PitchModel(
                step=reading.pitch.step,
                alteration=reading.pitch.alteration,
                octave=reading.pitch.octave,
            )
            return NoteReadingModel(
                kind="note",
                pitch=pitch,
                duration=_duration_model(reading.duration),
                tied_to_next=reading.tied_to_next,
            )
        case RestReading():
            return RestReadingModel(
                kind="rest",
                duration=_duration_model(reading.duration),
                is_full_measure=reading.is_full_measure,
            )

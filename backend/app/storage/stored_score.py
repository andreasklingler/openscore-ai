"""The score as it is stored in the database: Pydantic models and the conversions to and from it.

Inside the app a score is the frozen dataclasses of `app.domain.score`. In the database it is
the JSON of `StoredScore`, read back through Pydantic because data from the database is
boundary data. The domain constructors check every invariant again when a stored score is
turned back into a `Score`.

The JSON carries its own `format_version`, because Alembic migrates tables, not JSON contents.
Rules for changing the format:

- A new optional field with a default (lyrics, directions) keeps the format version: old JSON
  still reads.
- Any other change raises `CURRENT_SCORE_FORMAT_VERSION` and adds a named upgrade function
  from the old format, called by `stored_score_from_json`.
"""

from typing import Annotated, Final, Literal, assert_never

from pydantic import BaseModel, ConfigDict, Field

from app.domain.score.duration import Duration, NoteValue
from app.domain.score.element_id import element_id_from_text
from app.domain.score.events import Event, Note, Rest
from app.domain.score.measure import Measure, Voice
from app.domain.score.pitch import Pitch, Step
from app.domain.score.provenance import (
    AlternativeReading,
    BoundingBox,
    EventReading,
    NoteReading,
    Provenance,
    RestReading,
)
from app.domain.score.score import Part, Score
from app.domain.score.signatures import Clef, KeySignature, StaffClef, TimeSignature

CURRENT_SCORE_FORMAT_VERSION: Final = 1
"""The format that `stored_score_from_score` writes and `stored_score_from_json` reads."""


class UnsupportedScoreFormatError(ValueError):
    """Stored score JSON has a format version this code cannot read.

    A plain `ValueError`: it means a bug or a missing upgrade function, not a user error.
    """


class _StoredModel(BaseModel):
    """Base of the stored score models: immutable, strict, and no unknown fields."""

    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class StoredPitch(_StoredModel):
    """A stored `Pitch`."""

    step: Step
    alteration: int
    octave: int


class StoredDuration(_StoredModel):
    """A stored `Duration`."""

    note_value: NoteValue
    dots: int


class StoredBoundingBox(_StoredModel):
    """A stored `BoundingBox`."""

    x0: float
    y0: float
    x1: float
    y1: float


class StoredNoteReading(_StoredModel):
    """A stored `NoteReading`."""

    kind: Literal["note"] = "note"
    pitch: StoredPitch
    duration: StoredDuration
    tied_to_next: bool


class StoredRestReading(_StoredModel):
    """A stored `RestReading`."""

    kind: Literal["rest"] = "rest"
    duration: StoredDuration
    is_full_measure: bool


type StoredEventReading = Annotated[
    StoredNoteReading | StoredRestReading, Field(discriminator="kind")
]


class StoredAlternativeReading(_StoredModel):
    """A stored `AlternativeReading`."""

    reading: StoredEventReading
    confidence: float


class StoredProvenance(_StoredModel):
    """A stored `Provenance`."""

    page_number: int
    bounding_box: StoredBoundingBox
    confidence: float
    alternative_readings: tuple[StoredAlternativeReading, ...]


class StoredNote(_StoredModel):
    """A stored `Note`."""

    kind: Literal["note"] = "note"
    element_id: str
    pitch: StoredPitch
    duration: StoredDuration
    tied_to_next: bool
    provenance: StoredProvenance


class StoredRest(_StoredModel):
    """A stored `Rest`."""

    kind: Literal["rest"] = "rest"
    element_id: str
    duration: StoredDuration
    is_full_measure: bool
    provenance: StoredProvenance


type StoredEvent = Annotated[StoredNote | StoredRest, Field(discriminator="kind")]


class StoredVoice(_StoredModel):
    """A stored `Voice`."""

    voice_number: int
    staff_number: int
    events: tuple[StoredEvent, ...]


class StoredTimeSignature(_StoredModel):
    """A stored `TimeSignature`."""

    beats: int
    beat_unit: int


class StoredKeySignature(_StoredModel):
    """A stored `KeySignature`."""

    fifths: int


class StoredStaffClef(_StoredModel):
    """A stored `StaffClef`."""

    staff_number: int
    clef: Clef


class StoredMeasure(_StoredModel):
    """A stored `Measure`."""

    element_id: str
    index: int
    printed_number: str | None
    printed_time_signature: StoredTimeSignature | None
    printed_key_signature: StoredKeySignature | None
    printed_clefs: tuple[StoredStaffClef, ...]
    voices: tuple[StoredVoice, ...]
    provenance: StoredProvenance


class StoredPart(_StoredModel):
    """A stored `Part`."""

    element_id: str
    name: str
    measures: tuple[StoredMeasure, ...]


class StoredScore(_StoredModel):
    """A whole `Score` as stored in the `score_versions` table.

    Attributes:
        format_version: The stored format, always `CURRENT_SCORE_FORMAT_VERSION` here; older
            formats are upgraded before they become a `StoredScore`.
        title: The title, if known.
        composer: The composer, if known.
        parts: The parts in order.
    """

    format_version: Literal[1]  # change together with CURRENT_SCORE_FORMAT_VERSION
    title: str | None
    composer: str | None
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
        UnsupportedScoreFormatError: If the JSON has another format version.
        pydantic.ValidationError: If the JSON does not match `StoredScore`.
    """
    stored_format = _StoredScoreFormat.model_validate_json(json_text)
    if stored_format.format_version != CURRENT_SCORE_FORMAT_VERSION:
        message = (
            f"stored score format {stored_format.format_version} is not supported, "
            f"expected {CURRENT_SCORE_FORMAT_VERSION}"
        )
        raise UnsupportedScoreFormatError(message)
    return StoredScore.model_validate_json(json_text)


# From the domain score to the stored score


def stored_score_from_score(score: Score) -> StoredScore:
    """Convert a domain `Score` to the model that is stored as JSON.

    Args:
        score: The score to store.

    Returns:
        The same score as a `StoredScore` in the current format.
    """
    stored_parts = tuple(_stored_part_from_part(part) for part in score.parts)
    return StoredScore(
        format_version=CURRENT_SCORE_FORMAT_VERSION,
        title=score.title,
        composer=score.composer,
        parts=stored_parts,
    )


def _stored_part_from_part(part: Part) -> StoredPart:
    stored_measures = tuple(_stored_measure_from_measure(measure) for measure in part.measures)
    return StoredPart(element_id=part.element_id, name=part.name, measures=stored_measures)


def _stored_measure_from_measure(measure: Measure) -> StoredMeasure:
    stored_time_signature = None
    if measure.printed_time_signature is not None:
        stored_time_signature = StoredTimeSignature(
            beats=measure.printed_time_signature.beats,
            beat_unit=measure.printed_time_signature.beat_unit,
        )
    stored_key_signature = None
    if measure.printed_key_signature is not None:
        stored_key_signature = StoredKeySignature(fifths=measure.printed_key_signature.fifths)
    stored_clefs = tuple(
        StoredStaffClef(staff_number=staff_clef.staff_number, clef=staff_clef.clef)
        for staff_clef in measure.printed_clefs
    )
    stored_voices = tuple(_stored_voice_from_voice(voice) for voice in measure.voices)
    return StoredMeasure(
        element_id=measure.element_id,
        index=measure.index,
        printed_number=measure.printed_number,
        printed_time_signature=stored_time_signature,
        printed_key_signature=stored_key_signature,
        printed_clefs=stored_clefs,
        voices=stored_voices,
        provenance=_stored_provenance_from_provenance(measure.provenance),
    )


def _stored_voice_from_voice(voice: Voice) -> StoredVoice:
    stored_events = tuple(_stored_event_from_event(event) for event in voice.events)
    return StoredVoice(
        voice_number=voice.voice_number, staff_number=voice.staff_number, events=stored_events
    )


def _stored_event_from_event(event: Event) -> StoredNote | StoredRest:
    match event:
        case Note():
            return StoredNote(
                element_id=event.element_id,
                pitch=_stored_pitch_from_pitch(event.pitch),
                duration=_stored_duration_from_duration(event.duration),
                tied_to_next=event.tied_to_next,
                provenance=_stored_provenance_from_provenance(event.provenance),
            )
        case Rest():
            return StoredRest(
                element_id=event.element_id,
                duration=_stored_duration_from_duration(event.duration),
                is_full_measure=event.is_full_measure,
                provenance=_stored_provenance_from_provenance(event.provenance),
            )
        case _:
            assert_never(event)


def _stored_pitch_from_pitch(pitch: Pitch) -> StoredPitch:
    return StoredPitch(step=pitch.step, alteration=pitch.alteration, octave=pitch.octave)


def _stored_duration_from_duration(duration: Duration) -> StoredDuration:
    return StoredDuration(note_value=duration.note_value, dots=duration.dots)


def _stored_provenance_from_provenance(provenance: Provenance) -> StoredProvenance:
    bounding_box = provenance.bounding_box
    stored_bounding_box = StoredBoundingBox(
        x0=bounding_box.x0, y0=bounding_box.y0, x1=bounding_box.x1, y1=bounding_box.y1
    )
    stored_alternatives = tuple(
        StoredAlternativeReading(
            reading=_stored_reading_from_reading(alternative.reading),
            confidence=alternative.confidence,
        )
        for alternative in provenance.alternative_readings
    )
    return StoredProvenance(
        page_number=provenance.page_number,
        bounding_box=stored_bounding_box,
        confidence=provenance.confidence,
        alternative_readings=stored_alternatives,
    )


def _stored_reading_from_reading(reading: EventReading) -> StoredNoteReading | StoredRestReading:
    match reading:
        case NoteReading():
            return StoredNoteReading(
                pitch=_stored_pitch_from_pitch(reading.pitch),
                duration=_stored_duration_from_duration(reading.duration),
                tied_to_next=reading.tied_to_next,
            )
        case RestReading():
            return StoredRestReading(
                duration=_stored_duration_from_duration(reading.duration),
                is_full_measure=reading.is_full_measure,
            )
        case _:
            assert_never(reading)


# From the stored score back to the domain score


def score_from_stored_score(stored_score: StoredScore) -> Score:
    """Convert a stored score back to a domain `Score`.

    Args:
        stored_score: The validated stored score.

    Returns:
        The domain score, with every invariant checked by its constructors.

    Raises:
        app.domain.validation.InvalidDomainValueError: If the stored data breaks an invariant
            of the score model, e.g. a malformed element id or duplicate ids.
    """
    parts = tuple(_part_from_stored_part(stored_part) for stored_part in stored_score.parts)
    return Score(title=stored_score.title, composer=stored_score.composer, parts=parts)


def _part_from_stored_part(stored_part: StoredPart) -> Part:
    measures = tuple(
        _measure_from_stored_measure(stored_measure) for stored_measure in stored_part.measures
    )
    return Part(
        element_id=element_id_from_text(stored_part.element_id),
        name=stored_part.name,
        measures=measures,
    )


def _measure_from_stored_measure(stored_measure: StoredMeasure) -> Measure:
    time_signature = None
    if stored_measure.printed_time_signature is not None:
        time_signature = TimeSignature(
            beats=stored_measure.printed_time_signature.beats,
            beat_unit=stored_measure.printed_time_signature.beat_unit,
        )
    key_signature = None
    if stored_measure.printed_key_signature is not None:
        key_signature = KeySignature(fifths=stored_measure.printed_key_signature.fifths)
    clefs = tuple(
        StaffClef(staff_number=stored_clef.staff_number, clef=stored_clef.clef)
        for stored_clef in stored_measure.printed_clefs
    )
    voices = tuple(_voice_from_stored_voice(stored_voice) for stored_voice in stored_measure.voices)
    return Measure(
        element_id=element_id_from_text(stored_measure.element_id),
        index=stored_measure.index,
        printed_number=stored_measure.printed_number,
        printed_time_signature=time_signature,
        printed_key_signature=key_signature,
        printed_clefs=clefs,
        voices=voices,
        provenance=_provenance_from_stored_provenance(stored_measure.provenance),
    )


def _voice_from_stored_voice(stored_voice: StoredVoice) -> Voice:
    events = tuple(_event_from_stored_event(stored_event) for stored_event in stored_voice.events)
    return Voice(
        voice_number=stored_voice.voice_number,
        staff_number=stored_voice.staff_number,
        events=events,
    )


def _event_from_stored_event(stored_event: StoredNote | StoredRest) -> Event:
    match stored_event:
        case StoredNote():
            return Note(
                element_id=element_id_from_text(stored_event.element_id),
                pitch=_pitch_from_stored_pitch(stored_event.pitch),
                duration=_duration_from_stored_duration(stored_event.duration),
                tied_to_next=stored_event.tied_to_next,
                provenance=_provenance_from_stored_provenance(stored_event.provenance),
            )
        case StoredRest():
            return Rest(
                element_id=element_id_from_text(stored_event.element_id),
                duration=_duration_from_stored_duration(stored_event.duration),
                is_full_measure=stored_event.is_full_measure,
                provenance=_provenance_from_stored_provenance(stored_event.provenance),
            )
        case _:
            assert_never(stored_event)


def _pitch_from_stored_pitch(stored_pitch: StoredPitch) -> Pitch:
    return Pitch(
        step=stored_pitch.step, alteration=stored_pitch.alteration, octave=stored_pitch.octave
    )


def _duration_from_stored_duration(stored_duration: StoredDuration) -> Duration:
    return Duration(note_value=stored_duration.note_value, dots=stored_duration.dots)


def _provenance_from_stored_provenance(stored_provenance: StoredProvenance) -> Provenance:
    stored_box = stored_provenance.bounding_box
    bounding_box = BoundingBox(
        x0=stored_box.x0, y0=stored_box.y0, x1=stored_box.x1, y1=stored_box.y1
    )
    alternatives = tuple(
        AlternativeReading(
            reading=_reading_from_stored_reading(stored_alternative.reading),
            confidence=stored_alternative.confidence,
        )
        for stored_alternative in stored_provenance.alternative_readings
    )
    return Provenance(
        page_number=stored_provenance.page_number,
        bounding_box=bounding_box,
        confidence=stored_provenance.confidence,
        alternative_readings=alternatives,
    )


def _reading_from_stored_reading(
    stored_reading: StoredNoteReading | StoredRestReading,
) -> EventReading:
    match stored_reading:
        case StoredNoteReading():
            return NoteReading(
                pitch=_pitch_from_stored_pitch(stored_reading.pitch),
                duration=_duration_from_stored_duration(stored_reading.duration),
                tied_to_next=stored_reading.tied_to_next,
            )
        case StoredRestReading():
            return RestReading(
                duration=_duration_from_stored_duration(stored_reading.duration),
                is_full_measure=stored_reading.is_full_measure,
            )
        case _:
            assert_never(stored_reading)

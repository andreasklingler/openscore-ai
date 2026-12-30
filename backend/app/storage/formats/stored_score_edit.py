"""Accepted score edits as they are stored with a review decision, and the conversions.

A page retry replays the accepted edits in their original order, so they are stored exactly:
as the JSON of `StoredAcceptedEdits`, read back through Pydantic like any data from the
database. The edits contain stored readings and key signatures, so the JSON carries the score
format version and follows the same rules as `StoredScore` when the format changes.
"""

from typing import Annotated, Literal, assert_never

from pydantic import BaseModel, ConfigDict, Field

from app.domain.review.model.edits.bar_edit_types import (
    RestoreReadEvents,
    SetPrintedClef,
    SetPrintedKeySignature,
    SetVoice,
)
from app.domain.review.model.edits.note_edit_types import (
    AddChordNote,
    AppendRest,
    InsertEvent,
    KeepAsRead,
    RemoveChordNote,
    RemoveEvent,
    RemoveTie,
    ReplaceEvent,
)
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.edits.sign_edit_types import (
    SetArticulations,
    SetDynamic,
    SetLyrics,
    SetSpanner,
)
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.signatures import Clef
from app.storage.formats.stored_elements import (
    StoredDuration,
    StoredEventReading,
    StoredModel,
    StoredPitch,
)
from app.storage.formats.stored_mark_edit import (
    StoredMarkEdit,
    StoredSetArticulations,
    StoredSetDynamic,
    StoredSetLyrics,
    StoredSetSpanner,
    mark_edit_from_stored_mark_edit,
    stored_mark_edit_from_mark_edit,
)
from app.storage.formats.stored_score import (
    CURRENT_SCORE_FORMAT_VERSION,
    READABLE_SCORE_FORMAT_VERSIONS,
    ReadableScoreFormatVersion,
    StoredKeySignature,
    StoredVoice,
    UnsupportedScoreFormatError,
)
from app.storage.formats.stored_score_conversion import (
    stored_duration_from_duration,
    stored_event_reading_from_event_reading,
    stored_key_signature_from_key_signature,
    stored_voice_from_voice,
)
from app.storage.formats.stored_score_loading import (
    duration_from_stored_duration,
    event_reading_from_stored_event_reading,
    key_signature_from_stored_key_signature,
    voice_from_stored_voice,
)


class StoredReplaceEvent(StoredModel):
    """A stored `ReplaceEvent`."""

    kind: Literal["replace_event"] = "replace_event"
    element_id: str
    replacement: StoredEventReading


class StoredKeepAsRead(StoredModel):
    """A stored `KeepAsRead`."""

    kind: Literal["keep_as_read"] = "keep_as_read"
    element_id: str


class StoredRemoveTie(StoredModel):
    """A stored `RemoveTie`."""

    kind: Literal["remove_tie"] = "remove_tie"
    element_id: str


class StoredSetPrintedKeySignature(StoredModel):
    """A stored `SetPrintedKeySignature`."""

    kind: Literal["set_printed_key_signature"] = "set_printed_key_signature"
    element_id: str
    key_signature: StoredKeySignature | None


class StoredSetPrintedClef(StoredModel):
    """A stored `SetPrintedClef`."""

    kind: Literal["set_printed_clef"] = "set_printed_clef"
    element_id: str
    staff_number: int
    clef: Clef | None


class StoredAppendRest(StoredModel):
    """A stored `AppendRest`."""

    kind: Literal["append_rest"] = "append_rest"
    element_id: str
    voice_number: int
    rest_id: str
    duration: StoredDuration


class StoredRemoveEvent(StoredModel):
    """A stored `RemoveEvent`."""

    kind: Literal["remove_event"] = "remove_event"
    element_id: str


class StoredRemoveChordNote(StoredModel):
    """A stored `RemoveChordNote`."""

    kind: Literal["remove_chord_note"] = "remove_chord_note"
    element_id: str


class StoredAddChordNote(StoredModel):
    """A stored `AddChordNote`."""

    kind: Literal["add_chord_note"] = "add_chord_note"
    element_id: str
    note_id: str
    pitch: StoredPitch


class StoredInsertEvent(StoredModel):
    """A stored `InsertEvent`."""

    kind: Literal["insert_event"] = "insert_event"
    element_id: str
    voice_number: int
    event_id: str
    previous_element_id: str | None
    content: StoredEventReading


class StoredRestoreReadEvents(StoredModel):
    """A stored `RestoreReadEvents`."""

    kind: Literal["restore_read_events"] = "restore_read_events"
    element_id: str
    voice_number: int


class StoredSetVoice(StoredModel):
    """A stored `SetVoice`."""

    kind: Literal["set_voice"] = "set_voice"
    element_id: str
    voice: StoredVoice


type StoredScoreEditMember = (
    StoredReplaceEvent
    | StoredRemoveTie
    | StoredKeepAsRead
    | StoredMarkEdit
    | StoredSetPrintedKeySignature
    | StoredSetPrintedClef
    | StoredAppendRest
    | StoredRemoveEvent
    | StoredRemoveChordNote
    | StoredAddChordNote
    | StoredInsertEvent
    | StoredRestoreReadEvents
    | StoredSetVoice
)
"""A stored `ScoreEdit`. New edit kinds join this union, with their own `kind`."""

type StoredScoreEdit = Annotated[StoredScoreEditMember, Field(discriminator="kind")]
"""A stored `ScoreEdit`, read by its `kind`."""


class StoredAcceptedEdits(StoredModel):
    """The edits of one accepted decision, in the order they were applied.

    Attributes:
        format_version: The score format the edits are written in.
        edits: The edits, at least one.
    """

    format_version: ReadableScoreFormatVersion
    edits: tuple[StoredScoreEdit, ...] = Field(min_length=1)


class _StoredEditsFormat(BaseModel):
    """Only the format version of stored edits JSON, read before the rest of it."""

    model_config = ConfigDict(frozen=True, strict=True, extra="ignore")

    format_version: int


def stored_accepted_edits_from_json(json_text: str) -> StoredAcceptedEdits:
    """Read stored edits JSON, checking its format version first.

    Raises:
        UnsupportedScoreFormatError: If the format is not in `READABLE_SCORE_FORMAT_VERSIONS`.
        pydantic.ValidationError: If the JSON does not match `StoredAcceptedEdits`.
    """
    stored_format = _StoredEditsFormat.model_validate_json(json_text)
    if stored_format.format_version not in READABLE_SCORE_FORMAT_VERSIONS:
        message = (
            f"stored edits format {stored_format.format_version} is not supported, "
            f"expected one of {READABLE_SCORE_FORMAT_VERSIONS}"
        )
        raise UnsupportedScoreFormatError(message)
    return StoredAcceptedEdits.model_validate_json(json_text)


def stored_accepted_edits_from_edits(edits: tuple[ScoreEdit, ...]) -> StoredAcceptedEdits:
    """Convert the applied edits of an accepted decision to the model stored as JSON."""
    stored_edits = tuple(stored_score_edit_from_score_edit(edit) for edit in edits)
    return StoredAcceptedEdits(format_version=CURRENT_SCORE_FORMAT_VERSION, edits=stored_edits)


def edits_from_stored_accepted_edits(
    stored_accepted_edits: StoredAcceptedEdits,
) -> tuple[ScoreEdit, ...]:
    """Convert stored accepted edits back to domain edits, in their original order.

    Raises:
        app.domain.shared.validation.InvalidDomainValueError: If a stored edit breaks an invariant,
            e.g. a malformed element id.
    """
    return tuple(
        score_edit_from_stored_score_edit(stored_edit)
        for stored_edit in stored_accepted_edits.edits
    )


def _stored_signature_edit(
    edit: SetPrintedKeySignature | SetPrintedClef,
) -> StoredSetPrintedKeySignature | StoredSetPrintedClef:
    """Convert an edit of a printed signature to its stored model."""
    if isinstance(edit, SetPrintedClef):
        return StoredSetPrintedClef(
            element_id=edit.element_id, staff_number=edit.staff_number, clef=edit.clef
        )
    stored_key_signature = stored_key_signature_from_key_signature(edit.key_signature)
    return StoredSetPrintedKeySignature(
        element_id=edit.element_id, key_signature=stored_key_signature
    )


def stored_score_edit_from_score_edit(
    edit: ScoreEdit,
) -> StoredScoreEditMember:
    """Convert one domain edit to its stored model."""
    match edit:
        case ReplaceEvent():
            stored_replacement = stored_event_reading_from_event_reading(edit.replacement)
            return StoredReplaceEvent(element_id=edit.element_id, replacement=stored_replacement)
        case KeepAsRead():
            return StoredKeepAsRead(element_id=edit.element_id)
        case SetLyrics() | SetArticulations() | SetDynamic() | SetSpanner():
            return stored_mark_edit_from_mark_edit(edit)
        case RemoveTie():
            return StoredRemoveTie(element_id=edit.element_id)
        case SetPrintedKeySignature() | SetPrintedClef():
            return _stored_signature_edit(edit)
        case AppendRest():
            return StoredAppendRest(
                element_id=edit.element_id,
                voice_number=edit.voice_number,
                rest_id=edit.rest_id,
                duration=stored_duration_from_duration(edit.duration),
            )
        case RemoveEvent() | RemoveChordNote() | AddChordNote():
            return _stored_note_set_edit(edit)
        case InsertEvent():
            return StoredInsertEvent(
                element_id=edit.element_id,
                voice_number=edit.voice_number,
                event_id=edit.event_id,
                previous_element_id=edit.previous_element_id,
                content=stored_event_reading_from_event_reading(edit.content),
            )
        case RestoreReadEvents():
            return StoredRestoreReadEvents(
                element_id=edit.element_id, voice_number=edit.voice_number
            )
        case SetVoice():
            voice = stored_voice_from_voice(edit.voice)
            return StoredSetVoice(element_id=edit.element_id, voice=voice)
        case _:
            assert_never(edit)


def score_edit_from_stored_score_edit(
    stored_edit: StoredScoreEditMember,
) -> ScoreEdit:
    """Convert one stored edit back to a domain edit, checking its invariants."""
    element_id = element_id_from_text(stored_edit.element_id)
    match stored_edit:
        case StoredReplaceEvent():
            replacement = event_reading_from_stored_event_reading(stored_edit.replacement)
            return ReplaceEvent(element_id=element_id, replacement=replacement)
        case StoredKeepAsRead():
            return KeepAsRead(element_id=element_id)
        case StoredSetLyrics() | StoredSetArticulations() | StoredSetDynamic() | StoredSetSpanner():
            return mark_edit_from_stored_mark_edit(stored_edit)
        case StoredRemoveTie():
            return RemoveTie(element_id=element_id)
        case StoredSetPrintedKeySignature():
            key_signature = key_signature_from_stored_key_signature(stored_edit.key_signature)
            return SetPrintedKeySignature(element_id=element_id, key_signature=key_signature)
        case StoredSetPrintedClef():
            return SetPrintedClef(
                element_id=element_id, staff_number=stored_edit.staff_number, clef=stored_edit.clef
            )
        case StoredAppendRest():
            return AppendRest(
                element_id=element_id,
                voice_number=stored_edit.voice_number,
                rest_id=element_id_from_text(stored_edit.rest_id),
                duration=duration_from_stored_duration(stored_edit.duration),
            )
        case StoredRemoveEvent():
            return RemoveEvent(element_id=element_id)
        case StoredAddChordNote():
            return _add_chord_note_from_stored(stored_edit)
        case StoredRemoveChordNote():
            return RemoveChordNote(element_id=element_id)
        case StoredInsertEvent():
            return _insert_event_from_stored(stored_edit)
        case StoredRestoreReadEvents():
            return RestoreReadEvents(element_id=element_id, voice_number=stored_edit.voice_number)
        case StoredSetVoice():
            voice = voice_from_stored_voice(stored_edit.voice)
            return SetVoice(element_id=element_id, voice=voice)
        case _:
            assert_never(stored_edit)


def _stored_note_set_edit(
    edit: RemoveEvent | RemoveChordNote | AddChordNote,
) -> StoredRemoveEvent | StoredRemoveChordNote | StoredAddChordNote:
    """An edit that changes which notes and rests there are."""
    match edit:
        case RemoveEvent():
            return StoredRemoveEvent(element_id=edit.element_id)
        case RemoveChordNote():
            return StoredRemoveChordNote(element_id=edit.element_id)
        case AddChordNote():
            return _stored_add_chord_note(edit)
        case _:
            assert_never(edit)


def _stored_add_chord_note(edit: AddChordNote) -> StoredAddChordNote:
    pitch = StoredPitch(
        step=edit.pitch.step, alteration=edit.pitch.alteration, octave=edit.pitch.octave
    )
    return StoredAddChordNote(element_id=edit.element_id, note_id=edit.note_id, pitch=pitch)


def _add_chord_note_from_stored(stored_edit: StoredAddChordNote) -> AddChordNote:
    stored_pitch = stored_edit.pitch
    pitch = Pitch(
        step=stored_pitch.step, alteration=stored_pitch.alteration, octave=stored_pitch.octave
    )
    return AddChordNote(
        element_id=element_id_from_text(stored_edit.element_id),
        note_id=element_id_from_text(stored_edit.note_id),
        pitch=pitch,
    )


def _insert_event_from_stored(stored_edit: StoredInsertEvent) -> InsertEvent:
    previous = stored_edit.previous_element_id
    return InsertEvent(
        element_id=element_id_from_text(stored_edit.element_id),
        voice_number=stored_edit.voice_number,
        event_id=element_id_from_text(stored_edit.event_id),
        previous_element_id=None if previous is None else element_id_from_text(previous),
        content=event_reading_from_stored_event_reading(stored_edit.content),
    )

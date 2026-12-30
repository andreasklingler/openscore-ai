"""The stored form of edits of a bar as a whole."""

from typing import Literal

from app.domain.review.model.edits.bar_edit_types import (
    BarEdit,
    InsertBar,
    RemoveBar,
    SetPrintedClef,
    SetPrintedKeySignature,
)
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.signatures import Clef
from app.storage.formats.stored_elements import StoredModel
from app.storage.formats.stored_score import StoredKeySignature
from app.storage.formats.stored_score_conversion import stored_key_signature_from_key_signature
from app.storage.formats.stored_score_loading import key_signature_from_stored_key_signature


class StoredInsertBar(StoredModel):
    """A stored `InsertBar`."""

    kind: Literal["insert_bar"] = "insert_bar"
    element_id: str
    note_id: str
    is_after: bool
    bar_number: int


class StoredRemoveBar(StoredModel):
    """A stored `RemoveBar`."""

    kind: Literal["remove_bar"] = "remove_bar"
    element_id: str
    note_id: str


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


StoredBarEdit = (
    StoredSetPrintedKeySignature | StoredSetPrintedClef | StoredInsertBar | StoredRemoveBar
)


def stored_bar_edit_from_bar_edit(edit: BarEdit) -> StoredBarEdit:
    """Convert one domain edit to its stored model."""
    if isinstance(edit, SetPrintedClef):
        return StoredSetPrintedClef(
            element_id=edit.element_id, staff_number=edit.staff_number, clef=edit.clef
        )
    if isinstance(edit, SetPrintedKeySignature):
        stored_key_signature = stored_key_signature_from_key_signature(edit.key_signature)
        return StoredSetPrintedKeySignature(
            element_id=edit.element_id, key_signature=stored_key_signature
        )
    if isinstance(edit, RemoveBar):
        return StoredRemoveBar(element_id=edit.element_id, note_id=edit.note_id)
    return StoredInsertBar(
        element_id=edit.element_id,
        note_id=edit.note_id,
        is_after=edit.is_after,
        bar_number=edit.bar_number,
    )


def bar_edit_from_stored_bar_edit(stored_edit: StoredBarEdit) -> BarEdit:
    """Convert a stored edit back to the domain."""
    element_id = element_id_from_text(stored_edit.element_id)
    if isinstance(stored_edit, StoredSetPrintedClef):
        return SetPrintedClef(
            element_id=element_id, staff_number=stored_edit.staff_number, clef=stored_edit.clef
        )
    if isinstance(stored_edit, StoredSetPrintedKeySignature):
        key_signature = key_signature_from_stored_key_signature(stored_edit.key_signature)
        return SetPrintedKeySignature(element_id=element_id, key_signature=key_signature)
    note_id = element_id_from_text(stored_edit.note_id)
    if isinstance(stored_edit, StoredRemoveBar):
        return RemoveBar(element_id=element_id, note_id=note_id)
    return InsertBar(
        element_id=element_id,
        note_id=note_id,
        is_after=stored_edit.is_after,
        bar_number=stored_edit.bar_number,
    )

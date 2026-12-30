"""The stored forms of the edits of signs under, over and beside notes."""

from typing import Literal

from app.domain.review.model.edits.sign_edit_types import (
    SetArticulations,
    SetDynamic,
    SetKeySignature,
    SetLyrics,
    SetRepeatSigns,
    SetSpanner,
    SetTimeSignature,
    SetWords,
)
from app.domain.score.basics.element_id import ElementId, element_id_from_text
from app.domain.score.basics.signatures import KeySignature, TimeSignature
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import Dynamic
from app.domain.score.marks.spanners import SpannerKind
from app.storage.formats.stored_elements import StoredLyric
from app.storage.formats.stored_score import (
    StoredDirectionPlace,
    StoredModel,
    StoredRepeatMarks,
    StoredTimeSignature,
)
from app.storage.formats.stored_score_conversion import (
    stored_lyrics_from_lyrics,
    stored_place_from_place,
    stored_repeat_marks_from_repeat_marks,
)
from app.storage.formats.stored_score_loading import (
    lyrics_from_stored_lyrics,
    place_from_stored_place,
    repeat_marks_from_stored,
)


class StoredSetLyrics(StoredModel):
    """A stored `SetLyrics`."""

    kind: Literal["set_lyrics"] = "set_lyrics"
    element_id: str
    lyrics: tuple[StoredLyric, ...]


class StoredSetArticulations(StoredModel):
    """A stored `SetArticulations`."""

    kind: Literal["set_articulations"] = "set_articulations"
    element_id: str
    articulations: tuple[Articulation, ...]


class StoredSetDynamic(StoredModel):
    """A stored `SetDynamic`."""

    kind: Literal["set_dynamic"] = "set_dynamic"
    element_id: str
    measure_id: str
    place: StoredDirectionPlace
    dynamic: Dynamic | None


class StoredSetWords(StoredModel):
    """A stored `SetWords`."""

    kind: Literal["set_words"] = "set_words"
    element_id: str
    measure_id: str
    place: StoredDirectionPlace
    words: str


class StoredSetRepeatSigns(StoredModel):
    """A stored `SetRepeatSigns`."""

    kind: Literal["set_repeat_signs"] = "set_repeat_signs"
    element_id: str
    measure_id: str
    repeat_marks: StoredRepeatMarks


class StoredSetTimeSignature(StoredModel):
    """A stored `SetTimeSignature`."""

    kind: Literal["set_time_signature"] = "set_time_signature"
    element_id: str
    measure_id: str
    time_signature: StoredTimeSignature


class StoredSetKeySignature(StoredModel):
    """A stored `SetKeySignature`."""

    kind: Literal["set_key_signature"] = "set_key_signature"
    element_id: str
    measure_id: str
    fifths: int
    printed_fifths: int | None


class StoredSetSpanner(StoredModel):
    """A stored `SetSpanner`."""

    kind: Literal["set_spanner"] = "set_spanner"
    element_id: str
    spanner_kind: SpannerKind
    end_element_id: str | None


MarkEdit = (
    SetLyrics
    | SetArticulations
    | SetDynamic
    | SetWords
    | SetRepeatSigns
    | SetTimeSignature
    | SetKeySignature
    | SetSpanner
)
StoredMarkEdit = (
    StoredSetLyrics
    | StoredSetArticulations
    | StoredSetDynamic
    | StoredSetWords
    | StoredSetRepeatSigns
    | StoredSetTimeSignature
    | StoredSetKeySignature
    | StoredSetSpanner
)


def stored_mark_edit_from_mark_edit(
    edit: MarkEdit,
) -> StoredMarkEdit:
    """Convert an edit of what stands under or over a note to its stored model."""
    if isinstance(edit, SetSpanner):
        return StoredSetSpanner(
            element_id=edit.element_id,
            spanner_kind=edit.kind,
            end_element_id=edit.end_element_id,
        )
    if isinstance(edit, SetDynamic):
        return StoredSetDynamic(
            element_id=edit.element_id,
            measure_id=edit.measure_id,
            place=stored_place_from_place(edit.place),
            dynamic=edit.dynamic,
        )
    if isinstance(edit, SetRepeatSigns):
        return StoredSetRepeatSigns(
            element_id=edit.element_id,
            measure_id=edit.measure_id,
            repeat_marks=stored_repeat_marks_from_repeat_marks(edit.repeat_marks),
        )
    if isinstance(edit, SetTimeSignature | SetKeySignature):
        return _stored_signature_edit(edit)
    if isinstance(edit, SetWords):
        return StoredSetWords(
            element_id=edit.element_id,
            measure_id=edit.measure_id,
            place=stored_place_from_place(edit.place),
            words=edit.words,
        )
    if isinstance(edit, SetArticulations):
        return StoredSetArticulations(element_id=edit.element_id, articulations=edit.articulations)
    stored_lyrics = stored_lyrics_from_lyrics(edit.lyrics)
    return StoredSetLyrics(element_id=edit.element_id, lyrics=stored_lyrics)


def mark_edit_from_stored_mark_edit(
    stored_edit: StoredMarkEdit,
) -> MarkEdit:
    """Convert the stored edit of a sign under, over or beside a note."""
    element_id = element_id_from_text(stored_edit.element_id)
    if isinstance(stored_edit, StoredSetLyrics):
        return SetLyrics(
            element_id=element_id, lyrics=lyrics_from_stored_lyrics(stored_edit.lyrics)
        )
    if isinstance(stored_edit, StoredSetSpanner):
        end = stored_edit.end_element_id
        end_id = None if end is None else element_id_from_text(end)
        return SetSpanner(
            element_id=element_id, kind=stored_edit.spanner_kind, end_element_id=end_id
        )
    if isinstance(stored_edit, StoredSetDynamic):
        return SetDynamic(
            element_id=element_id,
            measure_id=element_id_from_text(stored_edit.measure_id),
            place=place_from_stored_place(stored_edit.place),
            dynamic=stored_edit.dynamic,
        )
    if isinstance(stored_edit, StoredSetRepeatSigns):
        return SetRepeatSigns(
            element_id=element_id,
            measure_id=element_id_from_text(stored_edit.measure_id),
            repeat_marks=repeat_marks_from_stored(stored_edit.repeat_marks),
        )
    if isinstance(stored_edit, StoredSetTimeSignature | StoredSetKeySignature):
        return _signature_edit(stored_edit=stored_edit, element_id=element_id)
    if isinstance(stored_edit, StoredSetWords):
        return SetWords(
            element_id=element_id,
            measure_id=element_id_from_text(stored_edit.measure_id),
            place=place_from_stored_place(stored_edit.place),
            words=stored_edit.words,
        )
    return SetArticulations(element_id=element_id, articulations=stored_edit.articulations)


def _stored_signature_edit(
    edit: SetTimeSignature | SetKeySignature,
) -> StoredSetTimeSignature | StoredSetKeySignature:
    if isinstance(edit, SetKeySignature):
        return StoredSetKeySignature(
            element_id=edit.element_id,
            measure_id=edit.measure_id,
            fifths=edit.key_signature.fifths,
            printed_fifths=(
                None if edit.printed_key_signature is None else edit.printed_key_signature.fifths
            ),
        )
    return StoredSetTimeSignature(
        element_id=edit.element_id,
        measure_id=edit.measure_id,
        time_signature=StoredTimeSignature(
            beats=edit.time_signature.beats, beat_unit=edit.time_signature.beat_unit
        ),
    )


def _signature_edit(
    *, stored_edit: StoredSetTimeSignature | StoredSetKeySignature, element_id: ElementId
) -> SetTimeSignature | SetKeySignature:
    measure_id = element_id_from_text(stored_edit.measure_id)
    if isinstance(stored_edit, StoredSetKeySignature):
        return SetKeySignature(
            element_id=element_id,
            measure_id=measure_id,
            key_signature=KeySignature(fifths=stored_edit.fifths),
            printed_key_signature=(
                None
                if stored_edit.printed_fifths is None
                else KeySignature(fifths=stored_edit.printed_fifths)
            ),
        )
    stored_time = stored_edit.time_signature
    return SetTimeSignature(
        element_id=element_id,
        measure_id=measure_id,
        time_signature=TimeSignature(beats=stored_time.beats, beat_unit=stored_time.beat_unit),
    )

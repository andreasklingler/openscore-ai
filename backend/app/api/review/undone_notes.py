"""What an undo answers with: what was taken back, to redo it from."""

from typing import Literal, assert_never

from pydantic import BaseModel, ConfigDict

from app.api.review.reading_models import (
    PitchModel,
    ReadingModel,
    RepeatMarksModel,
    TimeSignatureModel,
    reading_model,
    repeat_marks_model,
    time_signature_model,
)
from app.domain.review.corrections.user.bar_change import BarAction
from app.domain.review.model.records.undone_changes import (
    UndoneArticulations,
    UndoneBarChange,
    UndoneChange,
    UndoneChordNote,
    UndoneDynamic,
    UndoneInsertion,
    UndoneKeySignature,
    UndoneMark,
    UndonePutBack,
    UndoneRemoval,
    UndoneRepeatSigns,
    UndoneReplacement,
    UndoneSpanner,
    UndoneSyllable,
    UndoneTimeSignature,
    UndoneWords,
)
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import Dynamic
from app.domain.score.marks.spanners import SpannerKind


class UndoneReplacementResponse(BaseModel):
    """A changed note that is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["replaced"] = "replaced"
    element_id: str
    undone: ReadingModel
    restored: ReadingModel


class UndoneRemovalResponse(BaseModel):
    """A removed note that is back."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["removed"] = "removed"
    element_id: str
    restored: ReadingModel


class UndoneInsertionResponse(BaseModel):
    """An added note that is gone again; `element_id` is the note it followed."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["inserted"] = "inserted"
    element_id: str
    restored: ReadingModel
    content: ReadingModel


class UndoneChordNoteResponse(BaseModel):
    """A note added to a chord that is gone again, to redo the adding from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["chord_note"] = "chord_note"
    element_id: str
    restored: ReadingModel
    pitch: PitchModel


class UndoneMarkResponse(BaseModel):
    """A mistake of the sheet that is no longer marked."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["marked"] = "marked"
    element_id: str
    restored: ReadingModel


class UndoneSyllableResponse(BaseModel):
    """A syllable that is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["syllable"] = "syllable"
    element_id: str
    restored: ReadingModel
    verse_number: int
    undone_syllable: str
    restored_syllable: str


class UndoneArticulationsResponse(BaseModel):
    """Articulations that are as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["articulations"] = "articulations"
    element_id: str
    restored: ReadingModel
    undone_articulations: list[Articulation]
    restored_articulations: list[Articulation]


class UndoneRepeatSignsResponse(BaseModel):
    """Repeat signs that are as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["repeat_signs"] = "repeat_signs"
    element_id: str
    restored: ReadingModel
    undone_repeat_marks: RepeatMarksModel
    restored_repeat_marks: RepeatMarksModel


class UndoneTimeSignatureResponse(BaseModel):
    """A time signature that is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["time_signature"] = "time_signature"
    element_id: str
    restored: ReadingModel
    undone_time_signature: TimeSignatureModel
    restored_time_signature: TimeSignatureModel | None


class UndoneKeySignatureResponse(BaseModel):
    """A key that is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["key_signature"] = "key_signature"
    element_id: str
    restored: ReadingModel
    undone_key_fifths: int
    restored_key_fifths: int | None


class UndoneBarChangeResponse(BaseModel):
    """A bar that was added or removed and is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["bars"] = "bars"
    element_id: str
    restored: ReadingModel
    action: BarAction


class UndoneWordsResponse(BaseModel):
    """Words that are as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["words"] = "words"
    element_id: str
    restored: ReadingModel
    undone_words: str
    restored_words: str


class UndoneDynamicResponse(BaseModel):
    """A dynamic that is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["dynamic"] = "dynamic"
    element_id: str
    restored: ReadingModel
    undone_dynamic: Dynamic | None
    restored_dynamic: Dynamic | None


class UndoneSpannerResponse(BaseModel):
    """A slur or hairpin that is as before, to redo the change from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["spanner"] = "spanner"
    element_id: str
    restored: ReadingModel
    spanner_kind: SpannerKind
    undone_end_element_id: str | None
    restored_end_element_id: str | None


class UndonePutBackResponse(BaseModel):
    """A put back bar that is as before; there is nothing to redo it from."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["put_back"] = "put_back"
    element_id: str
    """The measure."""


UndoneNoteResponse = (
    UndoneReplacementResponse
    | UndoneRemovalResponse
    | UndoneInsertionResponse
    | UndoneChordNoteResponse
    | UndoneMarkResponse
    | UndoneSyllableResponse
    | UndoneArticulationsResponse
    | UndoneDynamicResponse
    | UndoneWordsResponse
    | UndoneRepeatSignsResponse
    | UndoneTimeSignatureResponse
    | UndoneKeySignatureResponse
    | UndoneBarChangeResponse
    | UndoneSpannerResponse
    | UndonePutBackResponse
)


def undone_response(undone: UndoneChange) -> UndoneNoteResponse:
    """The domain's undone change as the API writes it."""
    match undone:
        case UndoneReplacement():
            return UndoneReplacementResponse(
                element_id=undone.element_id,
                undone=reading_model(undone.undone),
                restored=reading_model(undone.restored),
            )
        case UndoneRemoval():
            return UndoneRemovalResponse(
                element_id=undone.element_id, restored=reading_model(undone.restored)
            )
        case UndonePutBack():
            return UndonePutBackResponse(element_id=undone.element_id)
        case (
            UndoneSyllable()
            | UndoneArticulations()
            | UndoneDynamic()
            | UndoneWords()
            | UndoneRepeatSigns()
        ):
            return _undone_annotation_response(undone)
        case UndoneTimeSignature() | UndoneKeySignature() | UndoneBarChange():
            return _undone_whole_bar_response(undone)
        case UndoneSpanner():
            return UndoneSpannerResponse(
                element_id=undone.element_id,
                restored=reading_model(undone.restored),
                spanner_kind=undone.kind,
                undone_end_element_id=undone.undone_end_element_id,
                restored_end_element_id=undone.restored_end_element_id,
            )
        case UndoneMark():
            return UndoneMarkResponse(
                element_id=undone.element_id, restored=reading_model(undone.restored)
            )
        case UndoneChordNote() | UndoneInsertion():
            return _undone_addition_response(undone)
        case _:
            assert_never(undone)


def _undone_whole_bar_response(
    undone: UndoneTimeSignature | UndoneKeySignature | UndoneBarChange,
) -> UndoneTimeSignatureResponse | UndoneKeySignatureResponse | UndoneBarChangeResponse:
    """A change of what holds for a whole bar, or of the bars themselves."""
    restored = reading_model(undone.restored)
    if isinstance(undone, UndoneBarChange):
        action = BarAction(undone.action)
        return UndoneBarChangeResponse(
            element_id=undone.element_id, restored=restored, action=action
        )
    if isinstance(undone, UndoneKeySignature):
        old_key = undone.restored_key_signature
        return UndoneKeySignatureResponse(
            element_id=undone.element_id,
            restored=restored,
            undone_key_fifths=undone.undone_key_signature.fifths,
            restored_key_fifths=None if old_key is None else old_key.fifths,
        )
    old_time = undone.restored_time_signature
    return UndoneTimeSignatureResponse(
        element_id=undone.element_id,
        restored=restored,
        undone_time_signature=time_signature_model(undone.undone_time_signature),
        restored_time_signature=None if old_time is None else time_signature_model(old_time),
    )


def _undone_addition_response(
    undone: UndoneChordNote | UndoneInsertion,
) -> UndoneChordNoteResponse | UndoneInsertionResponse:
    restored = reading_model(undone.restored)
    match undone:
        case UndoneChordNote():
            pitch = undone.pitch
            return UndoneChordNoteResponse(
                element_id=undone.element_id,
                restored=restored,
                pitch=PitchModel(step=pitch.step, alteration=pitch.alteration, octave=pitch.octave),
            )
        case UndoneInsertion():
            return UndoneInsertionResponse(
                element_id=undone.element_id,
                restored=restored,
                content=reading_model(undone.content),
            )
        case _:
            assert_never(undone)


def _undone_annotation_response(
    undone: UndoneSyllable | UndoneArticulations | UndoneDynamic | UndoneWords | UndoneRepeatSigns,
) -> (
    UndoneSyllableResponse
    | UndoneArticulationsResponse
    | UndoneDynamicResponse
    | UndoneWordsResponse
    | UndoneRepeatSignsResponse
):
    restored = reading_model(undone.restored)
    match undone:
        case UndoneSyllable():
            return UndoneSyllableResponse(
                element_id=undone.element_id,
                restored=restored,
                verse_number=undone.verse_number,
                undone_syllable=undone.undone_syllable,
                restored_syllable=undone.restored_syllable,
            )
        case UndoneArticulations():
            return UndoneArticulationsResponse(
                element_id=undone.element_id,
                restored=restored,
                undone_articulations=list(undone.undone_articulations),
                restored_articulations=list(undone.restored_articulations),
            )
        case UndoneRepeatSigns():
            return UndoneRepeatSignsResponse(
                element_id=undone.element_id,
                restored=restored,
                undone_repeat_marks=repeat_marks_model(undone.undone_repeat_marks),
                restored_repeat_marks=repeat_marks_model(undone.restored_repeat_marks),
            )
        case UndoneWords():
            return UndoneWordsResponse(
                element_id=undone.element_id,
                restored=restored,
                undone_words=undone.undone_words,
                restored_words=undone.restored_words,
            )
        case UndoneDynamic():
            return UndoneDynamicResponse(
                element_id=undone.element_id,
                restored=restored,
                undone_dynamic=undone.undone_dynamic,
                restored_dynamic=undone.restored_dynamic,
            )
        case _:
            assert_never(undone)

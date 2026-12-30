"""Score edits: the single changes a suggested fix is made of.

Each edit names its target by element id, so an accepted edit can be stored and applied again
after a page is read again (ids are stable). New fix kinds join the `ScoreEdit` union, and
pyright then points at every `match` that has to handle them.
"""

from typing import assert_never

from app.domain.review.model.edits.bar_edit_types import (
    InsertBar,
    RemoveBar,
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
from app.domain.score.basics.element_id import VoiceId, voice_id_of_bar, voice_id_of_element

type ScoreEdit = (
    ReplaceEvent
    | KeepAsRead
    | RemoveTie
    | SetLyrics
    | SetArticulations
    | SetDynamic
    | SetWords
    | SetRepeatSigns
    | SetSpanner
    | SetTimeSignature
    | SetKeySignature
    | SetPrintedKeySignature
    | SetPrintedClef
    | AppendRest
    | RemoveEvent
    | RemoveChordNote
    | AddChordNote
    | InsertEvent
    | RestoreReadEvents
    | SetVoice
    | InsertBar
    | RemoveBar
)
"""One change to a score. New fix kinds join this union."""


def voice_id_of_edit(edit: ScoreEdit) -> VoiceId | None:
    """The voice whose notes and rests the edit changes; None for signs of the bar."""
    match edit:
        case AppendRest() | InsertEvent() | RestoreReadEvents():
            return voice_id_of_bar(measure_id=edit.element_id, voice_number=edit.voice_number)
        case SetVoice():
            number = edit.voice.voice_number
            return voice_id_of_bar(measure_id=edit.element_id, voice_number=number)
        case (
            ReplaceEvent()
            | SetLyrics()
            | SetArticulations()
            | RemoveTie()
            | RemoveEvent()
            | RemoveChordNote()
            | AddChordNote()
        ):
            return voice_id_of_element(edit.element_id)
        case (
            SetPrintedKeySignature()
            | SetPrintedClef()
            | SetDynamic()
            | SetWords()
            | SetRepeatSigns()
            | SetSpanner()
            | SetTimeSignature()
            | SetKeySignature()
            | KeepAsRead()
            | InsertBar()
            | RemoveBar()
        ):
            return None
        case _:
            assert_never(edit)

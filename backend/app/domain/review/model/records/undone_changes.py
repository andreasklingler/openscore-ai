"""What an undo took back: what the user had done, and what the note says now."""

from dataclasses import dataclass

from app.domain.review.model.edits.bar_edit_types import BarAction
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch
from app.domain.score.basics.provenance import EventReading
from app.domain.score.basics.signatures import KeySignature, TimeSignature
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import Dynamic
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.marks.spanners import SpannerKind


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneReplacement:
    """A changed note that is as before, and what redo needs."""

    element_id: ElementId
    undone: EventReading
    """What the user had made it."""
    restored: EventReading
    """What it says now."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneRemoval:
    """A removed note that is back."""

    element_id: ElementId
    restored: EventReading


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneInsertion:
    """An added note that is gone again."""

    element_id: ElementId
    """The note or rest it followed."""
    restored: EventReading
    """What that one says."""
    content: EventReading
    """The note or rest that was added."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneChordNote:
    """A note added to a chord that is gone again."""

    element_id: ElementId
    """The note it joined."""
    restored: EventReading
    """What that one says."""
    pitch: Pitch
    """The pitch of the note that was added."""


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneMark:
    """A mistake of the sheet that is no longer marked."""

    element_id: ElementId
    restored: EventReading


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneSyllable:
    """A syllable that is as before; syllables are written with their hyphens."""

    element_id: ElementId
    restored: EventReading
    verse_number: int
    undone_syllable: str
    restored_syllable: str


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneArticulations:
    """The articulations of a note or rest that are as before."""

    element_id: ElementId
    restored: EventReading
    undone_articulations: tuple[Articulation, ...]
    restored_articulations: tuple[Articulation, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneWords:
    """The words at a note or rest that are as before."""

    element_id: ElementId
    restored: EventReading
    undone_words: str
    restored_words: str


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneRepeatSigns:
    """The repeat signs of a note's bar that are as before."""

    element_id: ElementId
    restored: EventReading
    undone_repeat_marks: RepeatMarks
    restored_repeat_marks: RepeatMarks


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneTimeSignature:
    """The time signature at a note's bar that is as before."""

    element_id: ElementId
    restored: EventReading
    undone_time_signature: TimeSignature
    restored_time_signature: TimeSignature | None


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneKeySignature:
    """The key at a note's bar that is as before."""

    element_id: ElementId
    restored: EventReading
    undone_key_signature: KeySignature
    restored_key_signature: KeySignature | None


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneBarChange:
    """A bar that was added or removed and is as before."""

    element_id: ElementId
    restored: EventReading
    action: BarAction


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneDynamic:
    """The dynamic at a note or rest that is as before."""

    element_id: ElementId
    restored: EventReading
    undone_dynamic: Dynamic | None
    restored_dynamic: Dynamic | None


@dataclass(frozen=True, slots=True, kw_only=True)
class UndoneSpanner:
    """A slur or hairpin from a note that is as before."""

    element_id: ElementId
    restored: EventReading
    kind: SpannerKind
    undone_end_element_id: ElementId | None
    restored_end_element_id: ElementId | None


@dataclass(frozen=True, slots=True, kw_only=True)
class UndonePutBack:
    """A put back bar, or one changed as a check proposed, that is as before.

    It is not redone: the history can put it back.
    """

    element_id: ElementId
    """The measure."""


UndoneNote = (
    UndoneReplacement
    | UndoneRemoval
    | UndoneInsertion
    | UndoneChordNote
    | UndoneMark
    | UndoneSyllable
    | UndoneArticulations
    | UndoneDynamic
    | UndoneWords
    | UndoneRepeatSigns
    | UndoneTimeSignature
    | UndoneKeySignature
    | UndoneBarChange
    | UndoneSpanner
)


UndoneChange = UndoneNote | UndonePutBack

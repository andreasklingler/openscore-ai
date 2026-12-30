"""Edits of the signs under, over and beside notes."""

from dataclasses import dataclass

from app.domain.score.basics.element_id import ElementId, require_valid_element_id
from app.domain.score.basics.signatures import KeySignature, TimeSignature
from app.domain.score.marks.articulation import Articulation
from app.domain.score.marks.directions import DirectionPlace, Dynamic
from app.domain.score.marks.lyrics import Lyric
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.marks.spanners import SpannerKind


@dataclass(frozen=True, slots=True, kw_only=True)
class SetLyrics:
    """Put these words on a note, in place of the ones it has; none removes them.

    Attributes:
        element_id: The note.
        lyrics: The syllables of the note, at most one per verse.
    """

    element_id: ElementId
    lyrics: tuple[Lyric, ...]

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetArticulations:
    """Put these marks on a note, in place of the ones it has; of a rest, only a fermata.

    On one note of a chord they go on the whole chord.

    Attributes:
        element_id: The note or rest.
        articulations: The marks, each at most once.
    """

    element_id: ElementId
    articulations: tuple[Articulation, ...]

    def __post_init__(self) -> None:
        """Check the element id format."""
        require_valid_element_id(self.element_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDynamic:
    """Put a dynamic at a place of a bar, in place of one there; none removes it.

    The place is kept, not worked out again: the user saw it in a score that may hold the AI's
    changes, and a new reading of the page may time the note differently.

    Attributes:
        element_id: The note or rest at which the user set it.
        measure_id: The bar.
        place: The time and staff in the bar.
        dynamic: The mark.
    """

    element_id: ElementId
    measure_id: ElementId
    place: DirectionPlace
    dynamic: Dynamic | None

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.measure_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetWords:
    """Put tempo or other words at a place of a bar, in place of those there.

    Attributes:
        element_id: The note or rest at which the user set them.
        measure_id: The bar.
        place: The time and staff in the bar.
        words: The words; empty removes them.
    """

    element_id: ElementId
    measure_id: ElementId
    place: DirectionPlace
    words: str

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.measure_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetRepeatSigns:
    """Give a bar these repeat signs and ending bracket, in every part.

    Attributes:
        element_id: The note or rest at which the user set them.
        measure_id: The bar of its part; the same bar of every other part gets the same.
        repeat_marks: The signs; without any, they are removed.
    """

    element_id: ElementId
    measure_id: ElementId
    repeat_marks: RepeatMarks

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.measure_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetTimeSignature:
    """Let a time signature hold from a bar to the next one written there, in every part.

    Attributes:
        element_id: The note or rest at which the user set it.
        measure_id: The bar of its part where it starts.
        time_signature: The time signature.
    """

    element_id: ElementId
    measure_id: ElementId
    time_signature: TimeSignature

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.measure_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetKeySignature:
    """The key the user set from a bar on.

    It says what that bar prints; the other bars and the notes the change reaches have edits
    of their own.

    Attributes:
        element_id: The note or rest at which the user set it.
        measure_id: The bar of its part where it starts.
        key_signature: The key as that part writes it.
        printed_key_signature: What the bar prints; none where the key holds there anyway.
    """

    element_id: ElementId
    measure_id: ElementId
    key_signature: KeySignature
    printed_key_signature: KeySignature | None

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        require_valid_element_id(self.measure_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetSpanner:
    """Let a slur or hairpin start at a note or rest and end at another, or remove it.

    It replaces the one of this kind that starts there.

    Attributes:
        element_id: The note or rest where it starts.
        kind: Slur or hairpin.
        end_element_id: The note or rest where it ends; none removes it.
    """

    element_id: ElementId
    kind: SpannerKind
    end_element_id: ElementId | None

    def __post_init__(self) -> None:
        """Check the element id formats."""
        require_valid_element_id(self.element_id)
        if self.end_element_id is not None:
            require_valid_element_id(self.end_element_id)


MarkBesideNotes = (
    SetDynamic | SetWords | SetRepeatSigns | SetTimeSignature | SetKeySignature | SetSpanner
)
"""Edits of signs that say nothing about a note: they claim nothing from the AI."""

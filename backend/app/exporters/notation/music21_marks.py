"""The music21 objects for marks: directions, articulations, slurs and hairpins.

Part of the music21 adapter (`music21_export.py`); no music21 object leaves the two.
"""

# music21's `Stream.insert` has a partly untyped signature, as in `music21_export.py`.
# pyright: reportUnknownMemberType=false

from collections.abc import Sequence
from typing import assert_never

from music21 import articulations as music21_articulations
from music21 import chord as music21_chord
from music21 import clef as music21_clef
from music21 import dynamics as music21_dynamics
from music21 import expressions as music21_expressions
from music21 import note as music21_note
from music21 import spanner as music21_spanner
from music21 import stream as music21_stream

from app.domain.score.basics.duration import (
    QUARTER_NOTES_PER_WHOLE_NOTE,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.marks.directions import (
    ClefChange,
    Direction,
    DynamicMark,
    RehearsalMark,
    WordsMark,
)
from app.domain.score.marks.spanners import (
    Spanner,
    SpannerKind,
)

type _Music21Element = music21_note.Note | music21_note.Rest | music21_chord.Chord


def music21_clef_of(clef: Clef) -> music21_clef.Clef:
    """Return the music21 clef of our clef."""
    match clef:
        case Clef.TREBLE:
            return music21_clef.TrebleClef()
        case Clef.BASS:
            return music21_clef.BassClef()
        case Clef.ALTO:
            return music21_clef.AltoClef()
        case Clef.TENOR:
            return music21_clef.TenorClef()
        case Clef.TREBLE_OCTAVE_DOWN:
            return music21_clef.Treble8vbClef()
        case _:
            assert_never(clef)


def insert_directions(
    *, music21_measure: music21_stream.Measure, directions: Sequence[Direction]
) -> None:
    """Put directions into a measure at their offsets."""
    for direction in directions:
        offset = direction.place.offset * QUARTER_NOTES_PER_WHOLE_NOTE
        music21_measure.insert(offset, _notation_direction(direction))


def _notation_direction(
    direction: Direction,
) -> (
    music21_dynamics.Dynamic
    | music21_expressions.TextExpression
    | music21_expressions.RehearsalMark
    | music21_clef.Clef
):
    """The object that stands for a direction."""
    match direction:
        case DynamicMark():
            return music21_dynamics.Dynamic(direction.dynamic.value)
        case WordsMark():
            words = music21_expressions.TextExpression(direction.text)
            # Without a placement, tempo words are drawn below the staff. music21 reads a string
            # here but types the attribute as `None`, hence the suppression.
            words.placement = "above"  # pyright: ignore[reportAttributeAccessIssue]
            return words
        case RehearsalMark():
            return music21_expressions.RehearsalMark(direction.text)
        case ClefChange():
            return music21_clef_of(direction.clef)
        case _:
            assert_never(direction)


def add_articulations(
    *,
    music21_element: music21_note.GeneralNote,
    articulations: tuple[Articulation, ...],
) -> None:
    """Put the marks on a note, chord or rest. A fermata is an expression in music21."""
    for articulation in articulations:
        match articulation:
            case Articulation.ACCENT:
                music21_element.articulations.append(music21_articulations.Accent())
            case Articulation.STACCATO:
                music21_element.articulations.append(music21_articulations.Staccato())
            case Articulation.TENUTO:
                music21_element.articulations.append(music21_articulations.Tenuto())
            case Articulation.MARCATO:
                music21_element.articulations.append(music21_articulations.StrongAccent())
            case Articulation.BREATH_MARK:
                music21_element.articulations.append(music21_articulations.BreathMark())
            case Articulation.FERMATA:
                fermata = music21_expressions.Fermata()
                fermata.type = "upright"
                music21_element.expressions.append(fermata)
            case _:
                assert_never(articulation)


def add_spanners(
    *, music21_staves: Sequence[music21_stream.Part], spanners: tuple[Spanner, ...]
) -> None:
    """Add a part's slurs and hairpins to its filled staves.

    A spanner with an end that is not written, because a bar correction removed it, is left out.
    """
    if not spanners:
        return
    elements_by_id = _elements_by_id(music21_staves)
    for spanner in spanners:
        start = elements_by_id.get(spanner.start_element_id)
        end = elements_by_id.get(spanner.end_element_id)
        if start is None or end is None:
            continue
        ends = [start] if start is end else [start, end]
        music21_staves[0].insert(0, _music21_spanner(kind=spanner.kind, ends=ends))


def _elements_by_id(
    music21_staves: Sequence[music21_stream.Part],
) -> dict[ElementId, _Music21Element]:
    """The written notes, chords and rests by element id; a chord stands for each of its notes."""
    elements_by_id: dict[ElementId, _Music21Element] = {}
    for music21_staff in music21_staves:
        for element in music21_staff.recurse().notesAndRests:
            if isinstance(element, music21_chord.Chord):
                for chord_note in element.notes:
                    elements_by_id[ElementId(str(chord_note.id))] = element
            elif isinstance(element, music21_note.Note | music21_note.Rest):
                elements_by_id[ElementId(str(element.id))] = element
    return elements_by_id


def _music21_spanner(*, kind: SpannerKind, ends: list[_Music21Element]) -> music21_spanner.Spanner:
    match kind:
        case SpannerKind.SLUR:
            return music21_spanner.Slur(ends)
        case SpannerKind.CRESCENDO:
            return music21_dynamics.Crescendo(ends)
        case SpannerKind.DIMINUENDO:
            return music21_dynamics.Diminuendo(ends)
        case _:
            assert_never(kind)

"""Read the marks of an answer-key part for `app.domain.comparison.mark_comparison`, with music21.

Part of the answer-key reader (`answer_key.py`); no music21 object leaves the two.
"""

# As in answer_key.py: music21's streams and attributes are partly untyped.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction

from music21 import articulations as music21_articulations
from music21 import chord as music21_chord
from music21 import clef as music21_clef
from music21 import dynamics as music21_dynamics
from music21 import expressions as music21_expressions
from music21 import note as music21_note
from music21 import repeat as music21_repeat
from music21 import spanner as music21_spanner
from music21 import stream as music21_stream
from music21.base import Music21Object

from app.domain.comparison.mark_comparison import (
    ComparedMark,
    MarkCategory,
    words_value,
)
from app.domain.score.basics.duration import (
    QUARTER_NOTES_PER_WHOLE_NOTE,
)
from app.domain.score.basics.score_position import (
    ScorePosition,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.score.marks.articulation import (
    Articulation,
)
from app.domain.score.marks.directions import (
    MEASURE_START,
    Dynamic,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerKeyStaff:
    """One staff of a part: the music21 stream and its measures."""

    music21_part: music21_stream.Part
    measures: list[music21_stream.Measure]


def compared_marks_of_answer_key_part(
    *, staves: Sequence[AnswerKeyStaff], voice_numbers_by_element: dict[int, int]
) -> tuple[ComparedMark, ...]:
    """Collect the marks of one part with their places.

    Args:
        staves: The part's staves from the top. music21 keeps the slurs and hairpins of all of
            them with the first.
        voice_numbers_by_element: The voice number of each note, chord and rest, by `id()`.

    Returns:
        Every mark the evaluation compares; other notation is ignored.
    """
    marks: list[ComparedMark] = []
    positions_by_note: dict[int, ScorePosition] = {}
    for staff in staves:
        for measure_index, measure in enumerate(staff.measures):
            # The end of the notes, which is before the bar line in a pickup bar too.
            notes_end = Fraction(measure.highestTime) / QUARTER_NOTES_PER_WHOLE_NOTE
            for element in measure.recurse():
                position = _position_of(
                    element=element, measure=measure, measure_index=measure_index
                )
                if isinstance(element, music21_note.GeneralNote):
                    positions_by_note[id(element)] = position
                # A clef written just before the bar line is the next measure's clef.
                if isinstance(element, music21_clef.Clef) and position.offset >= notes_end:
                    continue
                voice_number = voice_numbers_by_element.get(id(element))
                marks.extend(
                    replace(mark, voice_number=voice_number)
                    for mark in _marks_of_element(element=element, position=position)
                )
    for staff in staves:
        marks.extend(
            _spanner_marks(
                music21_part=staff.music21_part,
                positions_by_note=positions_by_note,
                voice_numbers_by_element=voice_numbers_by_element,
            )
        )
    return tuple(marks)


def _position_of(
    *, element: Music21Object, measure: music21_stream.Measure, measure_index: int
) -> ScorePosition:
    quarter_offset = Fraction(element.getOffsetInHierarchy(measure))
    offset = quarter_offset / QUARTER_NOTES_PER_WHOLE_NOTE
    return ScorePosition(measure_index=measure_index, offset=offset)


def _marks_of_element(*, element: Music21Object, position: ScorePosition) -> Iterator[ComparedMark]:
    if isinstance(element, music21_note.Note | music21_chord.Chord):
        for articulation in _articulations_of(element):
            yield ComparedMark(
                category=MarkCategory.ARTICULATION, position=position, value=articulation.value
            )
    elif isinstance(element, music21_dynamics.Dynamic):
        value = str(element.value)
        if value in Dynamic:
            yield ComparedMark(category=MarkCategory.DYNAMIC, position=position, value=value)
    elif isinstance(element, music21_expressions.TextExpression):
        yield _words_mark(text=str(element.content), position=position)
    elif isinstance(element, music21_repeat.RepeatExpression):
        # music21 reads words such as "Fine" or "D.C." as repeat expressions.
        text = str(element.getText())
        if not _is_repeat_symbol(element=element, text=text):
            yield _words_mark(text=text, position=position)
    elif isinstance(element, music21_expressions.RehearsalMark):
        yield ComparedMark(
            category=MarkCategory.REHEARSAL,
            position=position,
            value=str(element.content).strip(),
        )
    elif isinstance(element, music21_clef.Clef) and position.offset > MEASURE_START:
        clef = _known_clef(element)
        if clef is not None:
            yield ComparedMark(category=MarkCategory.CLEF, position=position, value=clef.value)


def _words_mark(*, text: str, position: ScorePosition) -> ComparedMark:
    return ComparedMark(category=MarkCategory.WORDS, position=position, value=words_value(text))


def _is_repeat_symbol(*, element: music21_repeat.RepeatExpression, text: str) -> bool:
    """Whether the expression is a segno or coda sign and not words."""
    if isinstance(element, music21_repeat.Segno):
        return True
    return isinstance(element, music21_repeat.Coda) and text == "Coda"


def _articulations_of(note: music21_note.Note | music21_chord.Chord) -> set[Articulation]:
    """The marks of a note that our types know; a fermata is an expression in music21."""
    articulations: set[Articulation] = set()
    for mark in (*note.articulations, *note.expressions):
        articulation = _articulation_of(mark)
        if articulation is not None:
            articulations.add(articulation)
    return articulations


def _articulation_of(mark: Music21Object) -> Articulation | None:
    # Checked by exact type: `StrongAccent` is a subclass of `Accent`, and music21 has finer
    # variants (such as staccatissimo) that our types do not tell apart from no mark.
    articulation_by_type: dict[type[Music21Object], Articulation] = {
        music21_articulations.Accent: Articulation.ACCENT,
        music21_articulations.Staccato: Articulation.STACCATO,
        music21_articulations.Tenuto: Articulation.TENUTO,
        music21_articulations.StrongAccent: Articulation.MARCATO,
        music21_articulations.BreathMark: Articulation.BREATH_MARK,
        music21_expressions.Fermata: Articulation.FERMATA,
    }
    return articulation_by_type.get(type(mark))


def _known_clef(clef: music21_clef.Clef) -> Clef | None:
    """Our clef of a music21 clef; `None` for a clef the score cannot hold."""
    clef_by_type: dict[type[music21_clef.Clef], Clef] = {
        music21_clef.TrebleClef: Clef.TREBLE,
        music21_clef.BassClef: Clef.BASS,
        music21_clef.AltoClef: Clef.ALTO,
        music21_clef.TenorClef: Clef.TENOR,
        music21_clef.Treble8vbClef: Clef.TREBLE_OCTAVE_DOWN,
    }
    return clef_by_type.get(type(clef))


def _spanner_marks(
    *,
    music21_part: music21_stream.Part,
    positions_by_note: dict[int, ScorePosition],
    voice_numbers_by_element: dict[int, int],
) -> Iterator[ComparedMark]:
    category_by_type: dict[type[music21_spanner.Spanner], MarkCategory] = {
        music21_spanner.Slur: MarkCategory.SLUR,
        music21_dynamics.Crescendo: MarkCategory.CRESCENDO,
        music21_dynamics.Diminuendo: MarkCategory.DIMINUENDO,
    }
    for spanner in music21_part.recurse().getElementsByClass(music21_spanner.Spanner):
        category = category_by_type.get(type(spanner))
        if category is None:
            continue
        start = positions_by_note.get(id(spanner.getFirst()))
        end = positions_by_note.get(id(spanner.getLast()))
        if start is None or end is None:
            continue
        voice_number = voice_numbers_by_element.get(id(spanner.getFirst()))
        yield ComparedMark(
            category=category, position=start, end_position=end, voice_number=voice_number
        )

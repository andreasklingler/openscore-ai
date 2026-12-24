"""Marks of answer keys and of parts, in the comparison."""

from dataclasses import replace

import pytest

from app.domain.comparison.mark_comparison import (
    MarkCategory,
)
from app.domain.comparison.score_comparison import (
    compare_scores,
    compared_score_from_score,
)
from app.domain.score.marks.directions import (
    DirectionPlace,
    Dynamic,
    DynamicMark,
)
from app.domain.score.model.score import (
    Score,
)
from app.evaluation.answers.answer_key import (
    compared_score_from_answer_key,
)
from app.exporters.notation.music21_export import (
    musicxml_from_score,
)
from tests.support.sample_scores import score_with_a_short_middle_measure


def _score_with_a_dynamic() -> Score:
    score = score_with_a_short_middle_measure()
    part = score.parts[0]
    mark = DynamicMark(place=DirectionPlace(), dynamic=Dynamic.MF)
    first_measure = replace(part.measures[0], directions=(mark,))
    marked_part = replace(part, measures=(first_measure, *part.measures[1:]))
    return replace(score, parts=(marked_part,))


def test_answer_key_reader_ignores_notation_the_score_cannot_hold() -> None:
    plain = musicxml_from_score(score_with_a_short_middle_measure())
    marked = plain.replace(
        b"</note>",
        b"<notations><articulations><staccatissimo /></articulations></notations></note>",
        1,
    )

    answer_key = compared_score_from_answer_key(marked)

    assert answer_key.parts[0].marks == ()


def test_compare_scores_counts_the_marks_of_a_part_the_ai_did_not_read() -> None:
    marked = _score_with_a_dynamic()
    transcribed = compared_score_from_score(marked)
    unread = replace(transcribed, parts=())

    comparison = compare_scores(transcribed=unread, answer_key=transcribed)

    (dynamics,) = comparison.mark_counts()
    assert (dynamics.matched_count, dynamics.answer_key_count) == (0, 1)


def _answer_key_marks(*, before_note: str = "", after_note: str = "") -> list[tuple[str, str]]:
    """The category and value of every mark of a one-measure answer key."""
    musicxml = f"""<?xml version="1.0"?>
    <score-partwise>
      <part-list><score-part id="P1"><part-name>S</part-name></score-part></part-list>
      <part id="P1"><measure number="1">
        <attributes><divisions>1</divisions></attributes>
        {before_note}
        <note><pitch><step>C</step><octave>4</octave></pitch>
          <duration>4</duration><type>whole</type></note>
        {after_note}
      </measure></part>
    </score-partwise>"""
    answer_key = compared_score_from_answer_key(musicxml.encode())
    return [(mark.category.value, mark.value) for mark in answer_key.parts[0].marks]


def _direction(contents: str) -> str:
    return f"<direction><direction-type>{contents}</direction-type></direction>"


@pytest.mark.parametrize("words", ["Fine", "D.C.", "rit."])
def test_answer_key_reader_reads_words_that_direct_repeats(words: str) -> None:
    marks = _answer_key_marks(before_note=_direction(f"<words>{words}</words>"))

    assert marks == [("words", words.lower())]


@pytest.mark.parametrize(
    "contents",
    ["<dynamics><fz /></dynamics>", "<dynamics><sffz /></dynamics>", "<segno />", "<coda />"],
)
def test_answer_key_reader_ignores_signs_the_score_cannot_hold(contents: str) -> None:
    assert _answer_key_marks(before_note=_direction(contents)) == []


def test_answer_key_reader_ignores_a_clef_the_score_cannot_hold() -> None:
    soprano_clef = "<attributes><clef><sign>C</sign><line>1</line></clef></attributes>"
    half_rest = "<note><rest /><duration>4</duration><type>whole</type></note>"

    assert _answer_key_marks(after_note=soprano_clef + half_rest) == []


def test_answer_key_reader_leaves_a_clef_before_the_bar_line_to_the_next_measure() -> None:
    bass_clef = "<attributes><clef><sign>F</sign><line>4</line></clef></attributes>"

    assert _answer_key_marks(after_note=bass_clef) == []


def _staff_note(*, step: str, staff: int, slur: str = "") -> str:
    """A quarter note of one staff, its voice numbered as MuseScore does: 1, then 5."""
    voice = 1 if staff == 1 else 5
    notations = f'<notations><slur type="{slur}"/></notations>' if slur else ""
    return (
        f"<note><pitch><step>{step}</step><octave>3</octave></pitch><duration>1</duration>"
        f"<voice>{voice}</voice><type>quarter</type><staff>{staff}</staff>{notations}</note>"
    )


def test_answer_key_reader_reads_a_slur_on_the_lower_staff_of_a_keyboard_part() -> None:
    contents = (
        "<attributes><divisions>1</divisions><staves>2</staves></attributes>"
        + _staff_note(step="C", staff=1)
        + _staff_note(step="D", staff=1)
        + "<backup><duration>2</duration></backup>"
        + _staff_note(step="E", staff=2, slur="start")
        + _staff_note(step="F", staff=2, slur="stop")
    )
    musicxml = (
        '<score-partwise version="4.0"><part-list><score-part id="P1">'
        "<part-name>Organ</part-name></score-part></part-list>"
        f'<part id="P1"><measure number="1">{contents}</measure></part></score-partwise>'
    )

    answer_key = compared_score_from_answer_key(musicxml.encode())

    (slur,) = answer_key.parts[0].marks
    assert slur.category == MarkCategory.SLUR
    assert slur.voice_number == 3

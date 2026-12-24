"""Marks of answer keys and of parts, in the comparison."""

import pytest

from app.domain.comparison.mark_comparison import MarkCategory
from app.evaluation.answers.answer_key import compared_score_from_answer_key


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

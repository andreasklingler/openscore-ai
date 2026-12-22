from fractions import Fraction

import pytest

from app.domain.comparison.score_comparison import (
    ComparedEvent,
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceInMeasure,
    ComparedVoiceLine,
)
from app.domain.score.instrument import Instrument
from app.domain.score.pitch import Pitch, Step
from app.evaluation.answer_key import (
    InvalidAnswerKeyError,
    compared_score_from_answer_key,
    survey_expectation_from_answer_key,
)

THREE_FOUR_ATTRIBUTES = """
<attributes>
  <divisions>2</divisions>
  <key><fifths>1</fifths></key>
  <time><beats>3</beats><beat-type>4</beat-type></time>
  <clef><sign>G</sign><line>2</line></clef>
</attributes>
"""
QUARTER_G4 = """
<note><pitch><step>G</step><octave>4</octave></pitch><duration>2</duration>
  <voice>1</voice><type>quarter</type></note>
"""
HALF_REST = "<note><rest/><duration>4</duration><voice>1</voice><type>half</type></note>"


def _musicxml(*, measures: str, part_count: int = 1) -> bytes:
    """A small hand-written score-partwise file whose parts all hold `measures`."""
    part_ids = [f"P{part_number}" for part_number in range(1, part_count + 1)]
    part_list = "".join(
        f'<score-part id="{part_id}"><part-name>Flute</part-name></score-part>'
        for part_id in part_ids
    )
    parts = "".join(f'<part id="{part_id}">{measures}</part>' for part_id in part_ids)
    text = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<score-partwise version="4.0">'
        f"<part-list>{part_list}</part-list>{parts}"
        "</score-partwise>"
    )
    return text.encode()


def _measure(*, number: int, contents: str) -> str:
    return f'<measure number="{number}">{contents}</measure>'


def test_answer_key_reader_reads_pitch_spelling_and_lengths_of_notes_and_rests() -> None:
    dotted_quarter_f_sharp = """
    <note><pitch><step>F</step><alter>1</alter><octave>4</octave></pitch><duration>3</duration>
      <voice>1</voice><type>quarter</type><dot/></note>
    """
    eighth_rest = "<note><rest/><duration>1</duration><voice>1</voice><type>eighth</type></note>"
    contents = THREE_FOUR_ATTRIBUTES + dotted_quarter_f_sharp + eighth_rest + QUARTER_G4
    musicxml_bytes = _musicxml(measures=_measure(number=1, contents=contents))

    compared_score = compared_score_from_answer_key(musicxml_bytes)

    expected_events = (
        ComparedEvent(
            kind=ComparedEventKind.NOTE,
            pitch=Pitch(step=Step.F, alteration=1, octave=4),
            length=Fraction(3, 8),
        ),
        ComparedEvent(kind=ComparedEventKind.REST, pitch=None, length=Fraction(1, 8)),
        ComparedEvent(
            kind=ComparedEventKind.NOTE,
            pitch=Pitch(step=Step.G, alteration=0, octave=4),
            length=Fraction(1, 4),
        ),
    )
    expected_measure = ComparedVoiceInMeasure(measure_index=0, events=expected_events)
    expected_line = ComparedVoiceLine(voice_number=1, measures=(expected_measure,))
    expected_part = ComparedPart(name="Flute", voice_lines=(expected_line,))
    assert compared_score == ComparedScore(measure_count=1, parts=(expected_part,))


def test_answer_key_reader_gives_a_full_measure_rest_the_measure_length() -> None:
    whole_measure_rest = '<note><rest measure="yes"/><duration>8</duration><voice>1</voice></note>'
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + whole_measure_rest)

    compared_score = compared_score_from_answer_key(_musicxml(measures=measures))

    assert compared_score.parts[0].voice_lines[0].events()[0].length == Fraction(3, 4)


def test_answer_key_reader_counts_measures_and_keeps_tied_notes_separate() -> None:
    tied_half_g4 = """
    <note><pitch><step>G</step><octave>4</octave></pitch><duration>4</duration>
      <tie type="start"/><voice>1</voice><type>half</type></note>
    """
    end_of_tie_g4 = """
    <note><pitch><step>G</step><octave>4</octave></pitch><duration>2</duration>
      <tie type="stop"/><voice>1</voice><type>quarter</type></note>
    """
    first_measure = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + QUARTER_G4 + tied_half_g4)
    second_measure = _measure(number=2, contents=end_of_tie_g4 + HALF_REST)

    compared_score = compared_score_from_answer_key(
        _musicxml(measures=first_measure + second_measure)
    )

    assert compared_score.measure_count == 2
    assert len(compared_score.parts[0].voice_lines[0].events()) == 4


def test_answer_key_reader_rejects_a_file_that_is_not_xml() -> None:
    with pytest.raises(InvalidAnswerKeyError, match="not readable MusicXML"):
        compared_score_from_answer_key(b"not xml")


def test_answer_key_reader_rejects_xml_that_is_not_musicxml() -> None:
    with pytest.raises(InvalidAnswerKeyError, match="not readable MusicXML"):
        compared_score_from_answer_key(b'<?xml version="1.0"?><notes/>')


def test_answer_key_reader_reads_each_part_with_its_name_in_score_order() -> None:
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + QUARTER_G4)

    compared_score = compared_score_from_answer_key(_musicxml(measures=measures, part_count=2))

    assert [part.name for part in compared_score.parts] == ["Flute", "Flute"]
    assert [len(part.voice_lines[0].events()) for part in compared_score.parts] == [1, 1]


def test_answer_key_reader_rejects_parts_with_different_measure_counts() -> None:
    first_measure = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + QUARTER_G4)
    second_measure = _measure(number=2, contents=QUARTER_G4)
    text = _musicxml(measures=first_measure, part_count=2).decode()
    longer_second_part = text.replace(
        f'<part id="P2">{first_measure}</part>',
        f'<part id="P2">{first_measure}{second_measure}</part>',
    )

    with pytest.raises(InvalidAnswerKeyError, match=r"different measure counts: \[1, 2\]"):
        compared_score_from_answer_key(longer_second_part.encode())


def test_answer_key_reader_reads_a_part_on_two_staves_as_one_part() -> None:
    two_staff_attributes = """
    <attributes><divisions>2</divisions><staves>2</staves>
      <clef number="1"><sign>G</sign><line>2</line></clef>
      <clef number="2"><sign>F</sign><line>4</line></clef></attributes>
    """
    lower_staff_rest = "<note><rest/><duration>2</duration><voice>5</voice><staff>2</staff></note>"
    backup = "<backup><duration>2</duration></backup>"
    upper_staff_note = QUARTER_G4.replace("</note>", "<staff>1</staff></note>")
    contents = two_staff_attributes + upper_staff_note + backup + lower_staff_rest
    measures = _measure(number=1, contents=contents)

    compared_score = compared_score_from_answer_key(_musicxml(measures=measures))

    (part,) = compared_score.parts
    assert part.staff_count == 2
    assert [line.voice_number for line in part.voice_lines] == [1, 3]
    assert [event.kind for event in part.voice_lines[1].events()] == [ComparedEventKind.REST]


def test_answer_key_reader_reads_two_voices_of_one_staff() -> None:
    second_voice_rest = "<note><rest/><duration>2</duration><voice>2</voice></note>"
    backup = "<backup><duration>2</duration></backup>"
    contents = THREE_FOUR_ATTRIBUTES + QUARTER_G4 + backup + second_voice_rest
    measures = _measure(number=1, contents=contents)

    compared_score = compared_score_from_answer_key(_musicxml(measures=measures))

    (part,) = compared_score.parts
    assert [line.voice_number for line in part.voice_lines] == [1, 2]
    assert [event.kind for event in part.voice_lines[0].events()] == [ComparedEventKind.NOTE]
    assert [event.kind for event in part.voice_lines[1].events()] == [ComparedEventKind.REST]


def test_answer_key_reader_rejects_three_voices_on_one_staff() -> None:
    backup = "<backup><duration>2</duration></backup>"
    other_voices = "".join(
        f"{backup}<note><rest/><duration>2</duration><voice>{voice}</voice></note>"
        for voice in (2, 3)
    )
    contents = THREE_FOUR_ATTRIBUTES + QUARTER_G4 + other_voices
    measures = _measure(number=1, contents=contents)

    with pytest.raises(InvalidAnswerKeyError, match="measure 1 has 3 voices on one staff"):
        compared_score_from_answer_key(_musicxml(measures=measures))


def test_answer_key_reader_reads_a_chord_as_its_pitches() -> None:
    chord_member_b4 = """
    <note><chord/><pitch><step>B</step><octave>4</octave></pitch><duration>2</duration>
      <voice>1</voice><type>quarter</type></note>
    """
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + QUARTER_G4 + chord_member_b4)

    compared_score = compared_score_from_answer_key(_musicxml(measures=measures))

    (event,) = compared_score.parts[0].voice_lines[0].events()
    assert event.kind == ComparedEventKind.CHORD
    assert event.chord_pitches == {
        Pitch(step=Step.G, alteration=0, octave=4),
        Pitch(step=Step.B, alteration=0, octave=4),
    }


def test_answer_key_reader_rejects_a_grace_note() -> None:
    grace_a4 = """
    <note><grace/><pitch><step>A</step><octave>4</octave></pitch>
      <voice>1</voice><type>eighth</type></note>
    """
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + grace_a4 + QUARTER_G4)

    with pytest.raises(InvalidAnswerKeyError, match="measure 1 has a grace note"):
        compared_score_from_answer_key(_musicxml(measures=measures))


def test_answer_key_reader_rejects_a_microtone() -> None:
    quarter_tone_g4 = """
    <note><pitch><step>G</step><alter>0.5</alter><octave>4</octave></pitch>
      <duration>2</duration><voice>1</voice><type>quarter</type></note>
    """
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + quarter_tone_g4)

    with pytest.raises(InvalidAnswerKeyError, match="measure 1 has a microtone"):
        compared_score_from_answer_key(_musicxml(measures=measures))


def test_answer_key_reader_rejects_an_unpitched_note() -> None:
    unpitched_quarter = """
    <note><unpitched><display-step>E</display-step><display-octave>4</display-octave></unpitched>
      <duration>2</duration><voice>1</voice><type>quarter</type></note>
    """
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + unpitched_quarter)

    with pytest.raises(InvalidAnswerKeyError, match="measure 1 holds the unsupported element"):
        compared_score_from_answer_key(_musicxml(measures=measures))


def test_answer_key_reader_rejects_an_alteration_beyond_a_double_sharp() -> None:
    triple_sharp_g4 = """
    <note><pitch><step>G</step><alter>3</alter><octave>4</octave></pitch>
      <duration>2</duration><voice>1</voice><type>quarter</type></note>
    """
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + triple_sharp_g4)

    with pytest.raises(InvalidAnswerKeyError, match="measure 1 has a value v1 cannot compare"):
        compared_score_from_answer_key(_musicxml(measures=measures))


def test_answer_key_reader_rejects_an_octave_below_zero() -> None:
    very_low_g = """
    <note><pitch><step>G</step><octave>-1</octave></pitch>
      <duration>2</duration><voice>1</voice><type>quarter</type></note>
    """
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + very_low_g)

    with pytest.raises(InvalidAnswerKeyError, match="octave"):
        compared_score_from_answer_key(_musicxml(measures=measures))


def test_answer_key_reader_rejects_a_note_without_length() -> None:
    zero_length_g4 = """
    <note><pitch><step>G</step><octave>4</octave></pitch>
      <duration>0</duration><voice>1</voice><type>quarter</type></note>
    """
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + zero_length_g4)

    with pytest.raises(InvalidAnswerKeyError, match="length must be positive"):
        compared_score_from_answer_key(_musicxml(measures=measures))


def test_answer_key_reader_gives_a_part_without_name_an_empty_name() -> None:
    measures = _measure(number=1, contents=THREE_FOUR_ATTRIBUTES + QUARTER_G4)
    unnamed = _musicxml(measures=measures).replace(b"<part-name>Flute</part-name>", b"")

    compared_score = compared_score_from_answer_key(unnamed)

    assert compared_score.parts[0].name == ""


def test_answer_key_reader_rejects_a_file_without_parts() -> None:
    empty_score = (
        b'<?xml version="1.0"?><score-partwise version="4.0"><part-list/></score-partwise>'
    )

    with pytest.raises(InvalidAnswerKeyError, match="holds no part"):
        compared_score_from_answer_key(empty_score)


def test_the_survey_expectation_names_instruments_and_singers() -> None:
    musicxml = b"""<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0">
  <work><work-title>Ave verum</work-title></work>
  <identification><creator type="composer">Mozart</creator></identification>
  <part-list>
    <score-part id="P1"><part-name>S. A.</part-name></score-part>
    <score-part id="P2"><part-name>Orgel</part-name></score-part>
  </part-list>
  <part id="P1"><measure number="1"/></part>
  <part id="P2"><measure number="1"/></part>
</score-partwise>
"""

    expectation = survey_expectation_from_answer_key(musicxml)

    assert expectation.title == "Ave verum"
    assert expectation.composer == "Mozart"
    assert expectation.performers == (None, None, Instrument.ORGAN)

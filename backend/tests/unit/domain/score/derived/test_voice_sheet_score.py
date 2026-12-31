"""The score of one voice sheet."""

from dataclasses import replace

from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.derived.voice_sheet_score import voice_sheet_score
from app.domain.score.marks.directions import DirectionPlace, WordsMark
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.model.score import Score
from tests.support.sample_part_scores import PartNotes, score_of_parts


def score_with_signs_above_the_soprano() -> Score:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CD",)),
        PartNotes(part_id="P2", name="Alto", measures=("EF",)),
    )
    soprano, alto = score.parts
    measure = replace(
        soprano.measures[0],
        directions=(WordsMark(place=DirectionPlace(), text="Andante"),),
        repeat_marks=RepeatMarks(ends_repeat=True),
    )
    return replace(score, parts=(replace(soprano, measures=(measure,)), alto))


def test_a_lower_part_gets_the_tempo_words_and_repeat_signs_of_the_score() -> None:
    score = score_with_signs_above_the_soprano()

    sheet = voice_sheet_score(score=score, part_ids=[element_id_from_text("P2")])

    (alto,) = sheet.parts
    assert alto.name == "Alto"
    assert alto.measures[0].directions == (WordsMark(place=DirectionPlace(), text="Andante"),)
    assert alto.measures[0].repeat_marks.ends_repeat


def test_two_parts_on_one_sheet_have_the_words_only_once() -> None:
    score = score_with_signs_above_the_soprano()
    part_ids = [element_id_from_text("P1"), element_id_from_text("P2")]

    sheet = voice_sheet_score(score=score, part_ids=part_ids)

    soprano, alto = sheet.parts
    assert len(soprano.measures[0].directions) == 1
    assert alto.measures[0].directions == ()


def test_expression_words_of_the_top_part_stay_with_it() -> None:
    score = score_with_signs_above_the_soprano()
    soprano, alto = score.parts
    dolce = WordsMark(place=DirectionPlace(), text="dolce")
    measure = replace(soprano.measures[0], directions=(dolce,))
    score = replace(score, parts=(replace(soprano, measures=(measure,)), alto))

    sheet = voice_sheet_score(score=score, part_ids=[element_id_from_text("P2")])

    assert sheet.parts[0].measures[0].directions == ()

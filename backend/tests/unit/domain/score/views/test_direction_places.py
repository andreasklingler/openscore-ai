from dataclasses import replace
from fractions import Fraction

from app.domain.score.marks.directions import (
    DirectionPlace,
    Dynamic,
    DynamicMark,
    WordsMark,
)
from app.domain.score.views.direction_places import measure_with_words, words_at
from tests.unit.domain.review.rule_checks.score_builders import measure_with_events

BAR_START = DirectionPlace(offset=Fraction(0), staff_number=1)
SECOND_BEAT = DirectionPlace(offset=Fraction(1, 4), staff_number=1)


def test_new_words_replace_those_at_their_place_only() -> None:
    directions = (
        WordsMark(place=BAR_START, text="Langsam"),
        DynamicMark(place=BAR_START, dynamic=Dynamic.P),
        WordsMark(place=SECOND_BEAT, text="rit."),
    )
    measure = replace(measure_with_events(index=1, events=()), directions=directions)

    changed = measure_with_words(measure=measure, place=BAR_START, words="Schnell")

    assert words_at(measure=changed, place=BAR_START) == "Schnell"
    assert words_at(measure=changed, place=SECOND_BEAT) == "rit."
    assert directions[1] in changed.directions


def test_two_words_at_one_place_are_read_as_one_line() -> None:
    measure = measure_with_events(index=1, events=())
    words = (
        WordsMark(place=BAR_START, text="Andante"),
        WordsMark(place=BAR_START, text="dolce"),
    )

    found = words_at(measure=replace(measure, directions=words), place=BAR_START)

    assert found == "Andante dolce"

from dataclasses import replace

import pytest

from app.domain.review.rule_checks.marks.broken_words import check_broken_words
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.model.events import Chord, Event, Note
from tests.unit.domain.review.rule_checks.marks.sung_scores import context_of_sung_bar
from tests.unit.domain.review.rule_checks.score_builders import context_of


@pytest.mark.parametrize(
    "syllables", [("Ky-", "-ri-", "-e"), ("Ky-", "", "-e"), ("Herr", "", "Gott")]
)
def test_words_whose_syllables_follow_each_other_are_fine(syllables: tuple[str, ...]) -> None:
    assert check_broken_words(context_of_sung_bar(*syllables)) == ()


@pytest.mark.parametrize(
    ("syllables", "message"),
    [
        (("Ky-", "Herr"), "The word of “Ky-” is not finished."),
        (("Herr", "Ky-"), "The word of “Ky-” is not finished."),
        (("Herr", "-e"), "The word of “-e” has no beginning."),
    ],
)
def test_a_word_with_a_missing_syllable_is_reported(
    syllables: tuple[str, ...], message: str
) -> None:
    (issue,) = check_broken_words(context_of_sung_bar(*syllables))

    assert issue.message == message


@pytest.mark.parametrize("syllables", [("Ky-", "Herr"), ("Herr", "-e"), ("Ky-",)])
def test_a_break_at_a_repeat_sign_is_left_alone(syllables: tuple[str, ...]) -> None:
    context = context_of_sung_bar(*syllables)
    (measure,) = context.score.parts[0].measures
    repeated = replace(measure, repeat_marks=RepeatMarks(ends_repeat=True))
    part = replace(context.score.parts[0], measures=(repeated,))

    issues = check_broken_words(context_of(replace(context.score, parts=(part,))))

    assert issues == ()


def test_the_notes_of_a_chord_share_their_words() -> None:
    context = context_of_sung_bar("A-", "-men")
    (measure,) = context.score.parts[0].measures
    (voice,) = measure.voices
    chords = tuple(_doubled(event) for event in voice.events)
    chorded = replace(measure, voices=(replace(voice, events=chords),))
    part = replace(context.score.parts[0], measures=(chorded,))

    assert check_broken_words(context_of(replace(context.score, parts=(part,)))) == ()


def _doubled(event: Event) -> Chord:
    assert isinstance(event, Note)
    twin = replace(event, element_id=element_id_from_text(f"{event.element_id}-n2"))
    return Chord(notes=(event, twin))

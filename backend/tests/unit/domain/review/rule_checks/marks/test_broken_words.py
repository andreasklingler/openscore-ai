import pytest

from app.domain.review.rule_checks.marks.broken_words import check_broken_words
from tests.unit.domain.review.rule_checks.marks.sung_scores import context_of_sung_bar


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

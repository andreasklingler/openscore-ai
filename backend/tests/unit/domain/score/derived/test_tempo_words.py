"""Which words over the music set the speed."""

import pytest

from app.domain.score.derived.tempo_words import is_tempo_text


@pytest.mark.parametrize("text", ["Andante con moto", "più mosso", "Etwas ruhiger", "♩ = 72"])
def test_words_that_set_the_speed_are_tempo_words(text: str) -> None:
    assert is_tempo_text(text)


@pytest.mark.parametrize("text", ["dolce", "solo", "espress."])
def test_words_about_the_manner_of_playing_are_not_tempo_words(text: str) -> None:
    assert not is_tempo_text(text)

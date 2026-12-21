from dataclasses import replace

from app.exporters.title_credits import (
    COMPOSER_PLACEMENT,
    DATE_PLACEMENT,
    TITLE_PLACEMENT,
    TitleCredit,
    title_credits_of_score,
)
from tests.unit.exporters.score_builders import C4, measure_of, note_of, score_of

UNTITLED_SCORE = score_of(
    (measure_of(index=0, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4),)),)
)


def test_title_composer_and_date_each_get_a_credit() -> None:
    score = replace(
        UNTITLED_SCORE, title="Evening Song", composer="Anonymous", date_text="Ostern 1891"
    )

    assert title_credits_of_score(score) == (
        TitleCredit(text="Evening Song", placement=TITLE_PLACEMENT),
        TitleCredit(text="Anonymous", placement=COMPOSER_PLACEMENT),
        TitleCredit(text="Ostern 1891", placement=DATE_PLACEMENT),
    )


def test_unknown_and_empty_texts_get_no_credit() -> None:
    score = replace(UNTITLED_SCORE, title=None, composer="", date_text="1891")

    assert title_credits_of_score(score) == (TitleCredit(text="1891", placement=DATE_PLACEMENT),)

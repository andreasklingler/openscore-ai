from dataclasses import replace

from app.exporters.notation.title_credits import (
    BLANK_PRINTED_LINE,
    COMPOSER_PLACEMENT,
    DATE_PLACEMENT,
    PRINTED_LINE_MAX_LENGTH,
    TITLE_PLACEMENT,
    TitleCredit,
    printed_title_credits_of_score,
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


def test_printed_credits_wrap_long_texts_and_keep_the_composer_below_the_title() -> None:
    score = replace(UNTITLED_SCORE, title="Ein langer Titel " * 8, composer="J. S. Bach")

    credits = printed_title_credits_of_score(score)

    texts = [credit.text for credit in credits]
    assert len(texts) == 5
    assert all(len(text) <= PRINTED_LINE_MAX_LENGTH for text in texts)
    assert texts[2:4] == [BLANK_PRINTED_LINE, BLANK_PRINTED_LINE]
    assert credits[4].text == "J. S. Bach"
    assert credits[4].placement.y_in_tenths < credits[1].placement.y_in_tenths


def test_printed_credits_without_composer_or_date_have_no_blank_lines() -> None:
    score = replace(UNTITLED_SCORE, title="Ave", composer=None, date_text=None)

    assert [credit.text for credit in printed_title_credits_of_score(score)] == ["Ave"]

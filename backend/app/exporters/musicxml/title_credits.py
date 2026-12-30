"""The texts printed above the music on the first page: title, composer and date.

MusicXML keeps them twice: as data (`work`, `identification`) and as `credit`, the text a
notation program prints on the page. Some programs print only the credits once a file has any,
so all three texts get one, not just the date.

The PDF's engraver, Verovio, prints each credit as one line, never wraps it, and puts the title
and the composer side by side, where long ones run into each other or off the page. For the PDF
the texts are therefore wrapped here, one credit per line, with the composer and date below the
title.
"""

import textwrap
from dataclasses import dataclass, replace
from enum import StrEnum

from app.domain.score.model.score import Score


class CreditAlignment(StrEnum):
    """The side of the text that sits at its horizontal position."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


@dataclass(frozen=True, slots=True, kw_only=True)
class CreditPlacement:
    """Where and how large a credit is printed.

    Positions are in tenths, MusicXML's unit: at the size the exporter writes (40 tenths are
    7 mm), an A4 page is 1200 tenths wide and 1697 tenths high.

    Attributes:
        x_in_tenths: Distance from the left edge of the page.
        y_in_tenths: Distance from the bottom edge of the page.
        alignment: The side of the text that sits at `x_in_tenths`.
        font_size: The font size in points.
    """

    x_in_tenths: int
    y_in_tenths: int
    alignment: CreditAlignment
    font_size: int


TITLE_PLACEMENT = CreditPlacement(
    x_in_tenths=600, y_in_tenths=1611, alignment=CreditAlignment.CENTER, font_size=22
)
COMPOSER_PLACEMENT = CreditPlacement(
    x_in_tenths=1114, y_in_tenths=1511, alignment=CreditAlignment.RIGHT, font_size=10
)
DATE_PLACEMENT = CreditPlacement(
    x_in_tenths=1114, y_in_tenths=1481, alignment=CreditAlignment.RIGHT, font_size=10
)
"""The usual page head: title centred on top, composer on the right, the date below them."""
VOICE_NAME_PLACEMENT = CreditPlacement(
    x_in_tenths=86, y_in_tenths=1511, alignment=CreditAlignment.LEFT, font_size=14
)
"""Whose sheet it is, on the left, where a player looks first."""

# At the engraved text size, a line this long of ordinary text, capitals too, fits an A4 page.
PRINTED_LINE_MAX_LENGTH = 70
PRINTED_LINE_HEIGHT_IN_TENTHS = 30
# An empty line that still takes up its height: the engraver drops a credit without any text.
BLANK_PRINTED_LINE = "\u00a0"


@dataclass(frozen=True, slots=True, kw_only=True)
class TitleCredit:
    """One text printed above the music.

    Attributes:
        text: The text as written on the sheet.
        placement: Where and how large it is printed.
    """

    text: str
    placement: CreditPlacement


def title_credits_of_score(score: Score) -> tuple[TitleCredit, ...]:
    """Return the credits of a score: title, composer and date, each only if known.

    Args:
        score: The score to read.

    Returns:
        The credits in the order title, composer, date.
    """
    possible_credits = (
        _credit_if_known(text=score.title, placement=TITLE_PLACEMENT),
        _credit_if_known(text=score.composer, placement=COMPOSER_PLACEMENT),
        _credit_if_known(text=score.date_text, placement=DATE_PLACEMENT),
    )
    return tuple(credit for credit in possible_credits if credit is not None)


def _credit_if_known(*, text: str | None, placement: CreditPlacement) -> TitleCredit | None:
    if not text:
        return None
    return TitleCredit(text=text, placement=placement)


def printed_title_credits_of_score(score: Score) -> tuple[TitleCredit, ...]:
    """Return the credits for an engraved page: one per line, none running into another.

    Args:
        score: The score to read.

    Returns:
        The title's lines, then the lines of composer and date. The latter start below the
        title, because blank lines on the right hold them down.
    """
    title_lines = _printed_lines(text=score.title, placement=TITLE_PLACEMENT)
    composer_lines = (
        *_printed_lines(text=score.composer, placement=COMPOSER_PLACEMENT),
        *_printed_lines(text=score.date_text, placement=DATE_PLACEMENT),
    )
    blank_line = TitleCredit(text=BLANK_PRINTED_LINE, placement=COMPOSER_PLACEMENT)
    blank_lines = (blank_line,) * len(title_lines) if composer_lines else ()
    right_column = (*blank_lines, *composer_lines)
    return (*_moved_down_line_by_line(title_lines), *_moved_down_line_by_line(right_column))


def voice_sheet_credits_of_score(*, score: Score, voice_name: str) -> tuple[TitleCredit, ...]:
    """Return the credits of a voice sheet: those of an engraved page, and whose sheet it is.

    Args:
        score: The score of the sheet.
        voice_name: The voice or voices on it, e.g. "Soprano".

    Returns:
        The printed credits, with the voice name on the left below the title.
    """
    title_lines = _printed_lines(text=score.title, placement=TITLE_PLACEMENT)
    blank_line = TitleCredit(text=BLANK_PRINTED_LINE, placement=VOICE_NAME_PLACEMENT)
    voice_name_lines = _printed_lines(text=voice_name, placement=VOICE_NAME_PLACEMENT)
    blank_lines_beside_title = (blank_line,) * len(title_lines)
    left_column = (*blank_lines_beside_title, *voice_name_lines)
    return (*printed_title_credits_of_score(score), *_moved_down_line_by_line(left_column))


def _printed_lines(*, text: str | None, placement: CreditPlacement) -> tuple[TitleCredit, ...]:
    """Wrap a text into lines that fit the page, each a credit; none if the text is unknown."""
    lines = textwrap.wrap(text or "", width=PRINTED_LINE_MAX_LENGTH)
    return tuple(TitleCredit(text=line, placement=placement) for line in lines)


def _moved_down_line_by_line(lines: tuple[TitleCredit, ...]) -> tuple[TitleCredit, ...]:
    """Place a column's lines under each other, starting at the title's height."""
    moved_lines: list[TitleCredit] = []
    for line_index, line in enumerate(lines):
        y_in_tenths = TITLE_PLACEMENT.y_in_tenths - line_index * PRINTED_LINE_HEIGHT_IN_TENTHS
        placement = replace(line.placement, y_in_tenths=y_in_tenths)
        moved_lines.append(replace(line, placement=placement))
    return tuple(moved_lines)

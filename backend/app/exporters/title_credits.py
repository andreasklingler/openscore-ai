"""The texts printed above the music on the first page: title, composer and date.

MusicXML keeps them twice: as data (`work`, `identification`) and as `credit`, the text a
notation program prints on the page. Some programs print only the credits once a file has any,
so all three texts get one, not just the date.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.domain.score.score import Score


class CreditAlignment(StrEnum):
    """The side of the text that sits at its horizontal position."""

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

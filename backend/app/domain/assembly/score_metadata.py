"""The title, composer and date of a sheet, taken from the pages that print them. Pure, no I/O."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.sheet.pages import (
    MultiStaffPage,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreMetadata:
    """Title, composer and date of the whole piece; each `None` where no page prints it.

    Attributes:
        title: The piece's title.
        composer: The composer, as printed.
        date_text: A date or year, as printed.
    """

    title: str | None = None
    composer: str | None = None
    date_text: str | None = None


def score_metadata_from_page_output(pages: Sequence[MultiStaffPage]) -> ScoreMetadata:
    """Take the title, composer and date, each from the lowest page that prints it.

    The three can come from different pages, for example a title page and the first page of
    music.

    Args:
        pages: The pages that were read, in any order.
    """
    pages_in_order = sorted(pages, key=_page_number_of)
    page_metadata = [page.metadata for page in pages_in_order]
    return ScoreMetadata(
        title=_first_printed_text([metadata.title for metadata in page_metadata]),
        composer=_first_printed_text([metadata.composer for metadata in page_metadata]),
        date_text=_first_printed_text([metadata.date_text for metadata in page_metadata]),
    )


def _page_number_of(page: MultiStaffPage) -> int:
    return page.page_number


def _first_printed_text(texts: Sequence[str | None]) -> str | None:
    """Return the first text that is neither missing nor empty."""
    for text in texts:
        if text:
            return text
    return None

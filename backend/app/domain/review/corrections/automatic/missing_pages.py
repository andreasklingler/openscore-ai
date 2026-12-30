"""Which pages a part's bars miss.

Pages of an added scan stand between others, so only a page found nowhere is missing.
"""

from collections.abc import Iterator
from itertools import pairwise

from app.domain.score.model.score import Part


def page_gaps(part: Part) -> Iterator[int]:
    """The first measure after each page missing from a part."""
    page_numbers = page_numbers_of(part)
    for before, after in pairwise(part.measures):
        skipped_pages = range(before.provenance.page_number + 1, after.provenance.page_number)
        is_page_missing = any(page not in page_numbers for page in skipped_pages)
        if is_page_missing:
            yield after.index


def page_numbers_of(part: Part) -> set[int]:
    """Every page the part has bars from."""
    return {measure.provenance.page_number for measure in part.measures}

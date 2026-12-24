"""A page image analyzed once for measuring: its ink and its staves.

Finding the staves scans the whole page, so the review service keeps analyzed pages in a cache
(`PageAnalysisCache`). The ink is kept packed, eight pixels per byte.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.imaging.pixels.page_pixels import (
    InkMask,
    gray_pixels_from_png,
    ink_mask_from_gray_pixels,
)
from app.imaging.pixels.staff_lines import (
    Staff,
    find_staves,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PageSize:
    """The size of a page image in pixels."""

    width: int
    height: int


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalyzedPage:
    """A page image ready for measuring.

    Attributes:
        ink: The page's ink mask.
        staves: The staves found on the page, top to bottom.
    """

    ink: InkMask
    staves: tuple[Staff, ...]

    @property
    def size(self) -> PageSize:
        """The page image's size in pixels."""
        page_height, page_width = self.ink.shape
        return PageSize(width=page_width, height=page_height)


@dataclass(frozen=True, slots=True, kw_only=True)
class PackedAnalyzedPage:
    """An analyzed page with its ink packed to an eighth of the memory, for caching.

    Attributes:
        packed_ink: The ink mask packed row by row with `numpy.packbits`.
        width: The page width in pixels, to unpack the rows.
        staves: The staves found on the page.
    """

    packed_ink: NDArray[np.uint8]
    width: int
    staves: tuple[Staff, ...]


def analyzed_page_from_png(png_bytes: bytes) -> AnalyzedPage:
    """Decode a page image, separate ink from paper and find the staves.

    Args:
        png_bytes: The page image as stored.

    Raises:
        UnreadablePageImageError: If the image cannot be decoded.
    """
    gray_pixels = gray_pixels_from_png(png_bytes)
    ink = ink_mask_from_gray_pixels(gray_pixels)
    return AnalyzedPage(ink=ink, staves=find_staves(ink))


def packed_analyzed_page(page: AnalyzedPage) -> PackedAnalyzedPage:
    """Pack an analyzed page for caching."""
    packed_ink = np.packbits(page.ink, axis=1)
    return PackedAnalyzedPage(packed_ink=packed_ink, width=page.ink.shape[1], staves=page.staves)


def unpacked_analyzed_page(packed_page: PackedAnalyzedPage) -> AnalyzedPage:
    """Unpack a cached page for measuring."""
    unpacked_ink = np.unpackbits(packed_page.packed_ink, axis=1, count=packed_page.width)
    return AnalyzedPage(ink=unpacked_ink.astype(np.bool_), staves=packed_page.staves)

"""Finds the layout of a prepared page image, so the page can be read with a layout hint.

The worker does this while it prepares a page and stores the layout with the page; the
evaluation runner does it for the pages it prepares itself. See docs/spec/modules/layout.md.
"""

import logging

from app.domain.sheet.layout import (
    PageLayout,
)
from app.domain.sheet.page_images import (
    PageImage,
)
from app.imaging.layout.page_layout import (
    page_layout_from_staves,
)
from app.imaging.pixels.page_analysis import (
    analyzed_page_from_png,
)

logger = logging.getLogger(__name__)


def find_page_layout(page_image: PageImage) -> PageLayout | None:
    """Find the systems, staves and bar lines on a prepared page image.

    Args:
        page_image: The page image as it is sent to the AI.

    Returns:
        The layout, without systems if the page shows no staff; None if the analysis failed.
        The page is then read without a layout hint.
    """
    try:
        # Layout finding is tuned to the usual resolution and finds less on larger pages. Its
        # boxes are relative to the page, so they fit the full-size image too.
        analyzed_page = analyzed_page_from_png(
            page_image.usual_size_png_bytes or page_image.png_bytes
        )
        return page_layout_from_staves(ink=analyzed_page.ink, staves=analyzed_page.staves)
    # The layout only helps the reading, so no error in the analysis of an unusual page may cost
    # the user the sheet. Only the error type is logged: messages may describe sheet contents.
    except Exception as error:  # noqa: BLE001 - see the comment above
        logger.error(
            "The layout of page %d was not found: unexpected %s",
            page_image.page_number,
            type(error).__name__,
        )
        return None

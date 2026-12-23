"""Cut one bar, across all its staves, out of a page image."""

import io

from PIL import Image

from app.domain.score.provenance import BoundingBox

HORIZONTAL_MARGIN = 0.02
"""Added left and right, as a share of the page width, so notes at a bar line are whole."""
VERTICAL_MARGIN = 0.03
"""Added above and below, as a share of the page height, for ledger lines and words."""


def bar_image_png(*, page_png: bytes, box: BoundingBox) -> bytes:
    """Return the part of the page inside the box and a margin around it, as a PNG."""
    with Image.open(io.BytesIO(page_png)) as page:
        width, height = page.size
        area = (
            int(max(box.x0 - HORIZONTAL_MARGIN, 0) * width),
            int(max(box.y0 - VERTICAL_MARGIN, 0) * height),
            int(min(box.x1 + HORIZONTAL_MARGIN, 1) * width),
            int(min(box.y1 + VERTICAL_MARGIN, 1) * height),
        )
        output = io.BytesIO()
        page.crop(area).save(output, format="PNG")
    return output.getvalue()

"""Cut one bar, across all its staves, out of a page image."""

import io
from collections.abc import Sequence

from PIL import Image

from app.domain.score.basics.provenance import (
    BoundingBox,
)

HORIZONTAL_MARGIN = 0.02
"""Added left and right, as a share of the page width, so notes at a bar line are whole."""
VERTICAL_MARGIN = 0.03
"""Added above and below, as a share of the page height, for ledger lines and words."""


SEPARATOR_HEIGHT = 12
"""Height of the grey line between two stacked pictures, in pixels."""
SEPARATOR_COLOR = (128, 128, 128)


def stacked_png(*, pictures: Sequence[bytes]) -> bytes:
    """Put the pictures below each other on white, a grey line between two, as one PNG."""
    images = [Image.open(io.BytesIO(picture)).convert("RGB") for picture in pictures]
    width = max(image.width for image in images)
    height = sum(image.height for image in images) + SEPARATOR_HEIGHT * (len(images) - 1)
    stacked = Image.new("RGB", (width, height), "white")
    top = 0
    for image in images:
        if top > 0:
            stacked.paste(SEPARATOR_COLOR, (0, top, width, top + SEPARATOR_HEIGHT))
            top += SEPARATOR_HEIGHT
        stacked.paste(image, (0, top))
        top += image.height
    output = io.BytesIO()
    stacked.save(output, format="PNG")
    return output.getvalue()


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

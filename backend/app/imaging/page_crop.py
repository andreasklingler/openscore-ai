"""Cut a horizontal band out of a page image."""

import io
import math

from PIL import Image


def cropped_page_png(*, png_bytes: bytes, top: float, bottom: float) -> bytes:
    """Return the full width of the page from `top` to `bottom`, as fractions of its height."""
    with Image.open(io.BytesIO(png_bytes)) as image:
        box = (0, math.floor(top * image.height), image.width, math.ceil(bottom * image.height))
        band = image.crop(box)
        output = io.BytesIO()
        band.save(output, format="PNG")
    return output.getvalue()

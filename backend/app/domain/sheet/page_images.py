"""Page images: one prepared image per PDF page, the input of transcription and review.

The same image is sent to the AI and shown beside the rendered score in review, so positions
the AI reports match what the user sees.
"""

from dataclasses import dataclass

from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
    require_at_least,
)

MINIMUM_IMAGE_SIDE_PIXELS = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class PageImage:
    """One PDF page, rendered in grayscale with its white margins cropped.

    Attributes:
        page_number: The page in the uploaded PDF, counted from 1.
        png_bytes: The image, PNG encoded.
        width_pixels: Width of the image.
        height_pixels: Height of the image.
        usual_size_png_bytes: The same page at the usual resolution, where `png_bytes` is
            larger. Layout finding is tuned to that size; it is not stored.
    """

    page_number: int
    png_bytes: bytes
    width_pixels: int
    height_pixels: int
    usual_size_png_bytes: bytes | None = None

    def __post_init__(self) -> None:
        """Check the page number, the image size and that there is an image at all."""
        require_at_least(
            field_name="page_number", value=self.page_number, minimum=FIRST_PAGE_NUMBER
        )
        require_at_least(
            field_name="width_pixels", value=self.width_pixels, minimum=MINIMUM_IMAGE_SIDE_PIXELS
        )
        require_at_least(
            field_name="height_pixels",
            value=self.height_pixels,
            minimum=MINIMUM_IMAGE_SIDE_PIXELS,
        )
        if len(self.png_bytes) == 0:
            message = "png_bytes must not be empty"
            raise InvalidDomainValueError(message)

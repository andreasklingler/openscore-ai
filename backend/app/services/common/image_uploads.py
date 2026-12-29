"""Turn an uploaded photo or picture of a page into a PDF, which the rest of the app reads."""

import io

from PIL import Image, ImageOps

from app.core.config import BYTES_PER_MEGABYTE, AppSettings
from app.domain.jobs.uploads import InvalidUploadError

_JPEG_SIGNATURE = b"\xff\xd8\xff"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_WHITE = (255, 255, 255, 255)
# A phone photo has 12 to 50 million pixels. Beyond this, unpacking one takes too much memory.
MAXIMUM_PICTURE_PIXELS = 60_000_000
# Modes of 16 and more bits per pixel, which the conversion to gray would turn white.
_DEEP_MODE_PREFIXES = ("I", "F")


def pdf_of_upload(*, content: bytes, settings: AppSettings) -> bytes:
    """The upload as a PDF: a JPG or PNG becomes its only page, anything else stays as it is.

    Raises:
        InvalidUploadError: A picture is too large or cannot be read.
    """
    is_picture = content.startswith((_JPEG_SIGNATURE, _PNG_SIGNATURE))
    if not is_picture:
        return content
    if len(content) > settings.max_upload_bytes:
        max_megabytes = settings.max_upload_bytes // BYTES_PER_MEGABYTE
        raise InvalidUploadError(message=f"The file is larger than {max_megabytes} MB.")
    try:
        return _one_page_pdf(picture=content, settings=settings)
    # Pillow raises `ValueError` for some broken files.
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise InvalidUploadError(message="The picture cannot be read.") from error


def _one_page_pdf(*, picture: bytes, settings: AppSettings) -> bytes:
    with Image.open(io.BytesIO(picture)) as opened:
        # Opening read only the header, so nothing large is in memory yet.
        _require_readable_kind(opened)
        # A phone stores a turned photo as it was held, with a note to turn it.
        upright = ImageOps.exif_transpose(opened).convert("RGBA")
    # Transparent paper is white paper.
    paper = Image.new(mode="RGBA", size=upright.size, color=_WHITE)
    on_paper = Image.alpha_composite(im1=paper, im2=upright)
    # One pixel stays one pixel when the page is rendered, unless the page got too large.
    pixels_per_inch = max(
        settings.page_render_dpi, max(on_paper.size) / settings.max_page_side_inches
    )
    pdf = io.BytesIO()
    on_paper.convert("L").save(pdf, format="PDF", resolution=pixels_per_inch)
    return pdf.getvalue()


def _require_readable_kind(picture: Image.Image) -> None:
    if picture.width * picture.height > MAXIMUM_PICTURE_PIXELS:
        megapixels = MAXIMUM_PICTURE_PIXELS // 1_000_000
        message = f"The picture has more than {megapixels} million pixels. Make it smaller."
        raise InvalidUploadError(message=message)
    if picture.mode.startswith(_DEEP_MODE_PREFIXES):
        message = "The picture has more than 8 bits per colour. Save it as an ordinary JPG."
        raise InvalidUploadError(message=message)

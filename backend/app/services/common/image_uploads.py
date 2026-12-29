"""Turn an uploaded photo or picture of a page into a PDF, which the rest of the app reads."""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import BYTES_PER_MEGABYTE, AppSettings
from app.domain.jobs.uploads import InvalidUploadError

_JPEG_SIGNATURE = b"\xff\xd8\xff"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_WHITE = (255, 255, 255, 255)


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
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise InvalidUploadError(message="The picture cannot be read.") from error


def _one_page_pdf(*, picture: bytes, settings: AppSettings) -> bytes:
    with Image.open(io.BytesIO(picture)) as opened:
        # A phone stores a turned photo as it was held, with a note to turn it.
        upright = ImageOps.exif_transpose(opened).convert("RGBA")
    # Transparent paper is white paper.
    on_paper = Image.alpha_composite(Image.new("RGBA", upright.size, _WHITE), upright)
    # One pixel stays one pixel when the page is rendered, unless the page got too large.
    pixels_per_inch = max(
        settings.page_render_dpi, max(on_paper.size) / settings.max_page_side_inches
    )
    pdf = io.BytesIO()
    on_paper.convert("L").save(pdf, format="PDF", resolution=pixels_per_inch)
    return pdf.getvalue()

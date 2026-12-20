"""Page preparation: turn an uploaded PDF into one grayscale page image per page.

Each page is rendered with pypdfium2 at the configured resolution, turned to grayscale and
cropped to its ink, so the AI gets a readable image with few wasted tokens
(docs/adr/0004-page-rendering-with-pypdfium2.md). No straightening in v1: input is real
scans.
"""

import io
import threading
from collections.abc import Sequence

import pypdfium2
from PIL import Image

from app.core.config import AppSettings
from app.domain.page_images import PageImage
from app.domain.uploads import PdfUnreadableError

POINTS_PER_INCH = 72
# Gray values below this count as ink; lighter pixels (paper, scanner noise) as margin.
INK_THRESHOLD = 200
INK_PIXEL = 255
MARGIN_PIXEL = 0
GRAY_LEVEL_COUNT = 256
PNG_FORMAT = "PNG"
PDF_UNREADABLE_MESSAGE = "The file is not a readable PDF with at least one page."

# PDFium is not thread-safe, and the API answers uploads on several threads.
_PDFIUM_LOCK = threading.Lock()


def count_pdf_pages(pdf_bytes: bytes) -> int:
    """Return how many pages the PDF has.

    Raises:
        PdfUnreadableError: The bytes are not a PDF that PDFium can open, or it has no pages.
    """
    with _PDFIUM_LOCK:
        document = _open_pdf_with_pages(pdf_bytes)
        try:
            return len(document)
        finally:
            document.close()


def page_images_from_pdf(*, pdf_bytes: bytes, settings: AppSettings) -> list[PageImage]:
    """Render every page of the PDF in grayscale at `settings.page_render_dpi`, margins cropped.

    Raises:
        PdfUnreadableError: The bytes are not a PDF that PDFium can open, or it has no pages.
    """
    render_scale = settings.page_render_dpi / POINTS_PER_INCH
    with _PDFIUM_LOCK:
        document = _open_pdf_with_pages(pdf_bytes)
        try:
            rendered_pages = _render_pages_in_grayscale(
                document=document, render_scale=render_scale
            )
        finally:
            document.close()

    page_images: list[PageImage] = []
    for page_index, rendered_page in enumerate(rendered_pages):
        cropped_page = crop_white_margins(rendered_page)
        page_image = PageImage(
            page_number=page_index + 1,
            png_bytes=_png_bytes_of(cropped_page),
            width_pixels=cropped_page.width,
            height_pixels=cropped_page.height,
        )
        page_images.append(page_image)
    return page_images


def crop_white_margins(image: Image.Image) -> Image.Image:
    """Cut the image down to the smallest rectangle holding all ink.

    A page without any ink (blank) is returned whole, so it still becomes a page image.

    Args:
        image: A grayscale (mode `L`) page image.
    """
    ink_lookup_table = [
        INK_PIXEL if gray_value < INK_THRESHOLD else MARGIN_PIXEL
        for gray_value in range(GRAY_LEVEL_COUNT)
    ]
    ink_mask = image.point(ink_lookup_table)
    ink_bounding_box = ink_mask.getbbox()
    if ink_bounding_box is None:
        return image
    return image.crop(ink_bounding_box)


def _open_pdf_with_pages(pdf_bytes: bytes) -> pypdfium2.PdfDocument:
    """Open the PDF, or raise `PdfUnreadableError` if it cannot be opened or has no pages.

    PDFium itself refuses to open a PDF without pages, so one check covers both cases.
    """
    try:
        return pypdfium2.PdfDocument(pdf_bytes)
    except pypdfium2.PdfiumError as error:
        raise PdfUnreadableError(message=PDF_UNREADABLE_MESSAGE) from error


def _render_pages_in_grayscale(
    *, document: pypdfium2.PdfDocument, render_scale: float
) -> Sequence[Image.Image]:
    """Render each page of the open document to a grayscale image, in page order."""
    rendered_pages: list[Image.Image] = []
    for page_index in range(len(document)):
        page = document[page_index]
        try:
            bitmap = page.render(scale=render_scale, grayscale=True)
            rendered_pages.append(bitmap.to_pil())
        finally:
            page.close()
    return rendered_pages


def _png_bytes_of(image: Image.Image) -> bytes:
    """Encode the image as PNG. Pillow writes no timestamp, so equal images give equal bytes."""
    buffer = io.BytesIO()
    image.save(buffer, format=PNG_FORMAT)
    return buffer.getvalue()

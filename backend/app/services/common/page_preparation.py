"""Page preparation: turn an uploaded PDF into one grayscale page image per page.

Each page is rendered with pypdfium2 at the configured resolution, turned to grayscale and
cropped to its ink, so the AI gets a readable image with few wasted tokens
(docs/adr/0004-page-rendering-with-pypdfium2.md). No straightening in v1: input is real
scans.
"""

import io
import math
import threading
from dataclasses import replace

import pypdfium2
from PIL import Image
from pypdfium2.raw import FPDF_PAGEOBJ_IMAGE

from app.core.config import (
    AppSettings,
)
from app.domain.jobs.uploads import (
    PdfPageTooLargeError,
    PdfUnreadableError,
)
from app.domain.score.basics.provenance import (
    FIRST_PAGE_NUMBER,
)
from app.domain.sheet.page_images import (
    PageImage,
)

POINTS_PER_INCH = 72
# Full-size rendering follows the scan's resolution up to these limits; more only adds cost.
MAXIMUM_SCAN_RENDER_DPI = 400
MAXIMUM_SCAN_RENDER_SIDE_PIXELS = 6000
# An image narrower than this share of its page is a stamp or logo, not the scan.
SCAN_IMAGE_MINIMUM_WIDTH_SHARE = 0.5
# Gray values below this count as ink; lighter pixels (paper, scanner noise) as margin.
INK_THRESHOLD = 200
INK_PIXEL = 255
MARGIN_PIXEL = 0
GRAY_LEVEL_COUNT = 256
PNG_FORMAT = "PNG"
PDF_UNREADABLE_MESSAGE = "The file is not a readable PDF with at least one page."

# PDFium is not thread-safe, and the API answers uploads on several threads.
_PDFIUM_LOCK = threading.Lock()


def count_pdf_pages(*, pdf_bytes: bytes, settings: AppSettings) -> int:
    """Return how many pages the PDF has, after checking that no page is too large to render.

    Raises:
        PdfUnreadableError: The bytes are not a PDF that PDFium can open, or it has no pages.
        PdfPageTooLargeError: A page is larger than `settings.max_page_side_inches`.
    """
    with _PDFIUM_LOCK:
        document = _open_pdf_with_pages(pdf_bytes)
        try:
            _check_page_sizes(document=document, max_page_side_inches=settings.max_page_side_inches)
            return len(document)
        finally:
            document.close()


def page_images_from_pdf(*, pdf_bytes: bytes, settings: AppSettings) -> list[PageImage]:
    """Render every page of the PDF in grayscale at `settings.page_render_dpi`, margins cropped.

    With `settings.transcription_full_size_images`, a scanned page is rendered at the scan's own
    resolution where that is higher.

    Each page is cropped and encoded right after it is rendered, so only one full-size bitmap
    is in memory at a time.

    Raises:
        PdfUnreadableError: The bytes are not a PDF that PDFium can open, or it has no pages.
        PdfPageTooLargeError: A page is larger than `settings.max_page_side_inches`.
    """
    page_images: list[PageImage] = []
    with _PDFIUM_LOCK:
        document = _open_pdf_with_pages(pdf_bytes)
        try:
            _check_page_sizes(document=document, max_page_side_inches=settings.max_page_side_inches)
            for page_index in range(len(document)):
                page_images.append(
                    _page_image_of_page(document=document, page_index=page_index, settings=settings)
                )
        finally:
            document.close()
    return page_images


def crop_white_margins(image: Image.Image) -> Image.Image:
    """Cut the image down to the smallest rectangle holding all ink.

    A page without any ink (blank) is returned whole, so it still becomes a page image.

    Args:
        image: A grayscale (mode `L`) page image.
    """
    ink_bounding_box = _ink_bounding_box(image)
    if ink_bounding_box is None:
        return image
    return image.crop(ink_bounding_box)


def _ink_bounding_box(image: Image.Image) -> tuple[int, int, int, int] | None:
    """The smallest rectangle holding all ink, or None on a blank page."""
    ink_lookup_table = [
        INK_PIXEL if gray_value < INK_THRESHOLD else MARGIN_PIXEL
        for gray_value in range(GRAY_LEVEL_COUNT)
    ]
    ink_mask = image.point(ink_lookup_table)
    return ink_mask.getbbox()


def _open_pdf_with_pages(pdf_bytes: bytes) -> pypdfium2.PdfDocument:
    """Open the PDF, or raise `PdfUnreadableError` if it cannot be opened or has no pages.

    PDFium itself refuses to open a PDF without pages, so one check covers both cases.
    """
    try:
        return pypdfium2.PdfDocument(pdf_bytes)
    except pypdfium2.PdfiumError as error:
        raise PdfUnreadableError(message=PDF_UNREADABLE_MESSAGE) from error


def _check_page_sizes(*, document: pypdfium2.PdfDocument, max_page_side_inches: float) -> None:
    """Raise `PdfPageTooLargeError` if any page is too large to render safely.

    Checked before anything is rendered: a huge page could take all memory, and a worker
    killed for that would meet the same job again after every restart.
    """
    max_page_side_points = max_page_side_inches * POINTS_PER_INCH
    for page_index in range(len(document)):
        page = document[page_index]
        try:
            width_points, height_points = page.get_size()
        finally:
            page.close()
        longest_side_points = max(width_points, height_points)
        if longest_side_points > max_page_side_points:
            page_number = page_index + FIRST_PAGE_NUMBER
            message = (
                f"Page {page_number} is larger than {max_page_side_inches:g} inches on one side."
            )
            raise PdfPageTooLargeError(message=message)


def _page_image_of_page(
    *, document: pypdfium2.PdfDocument, page_index: int, settings: AppSettings
) -> PageImage:
    """Render, crop and encode the page at `page_index` (counted from 0).

    A page rendered larger than usual also gets a rendering at the usual resolution, for
    layout finding.
    """
    render_dpi = _render_dpi(document=document, page_index=page_index, settings=settings)
    rendered_page = _render_page_in_grayscale(
        document=document, page_index=page_index, render_scale=render_dpi / POINTS_PER_INCH
    )
    page_image = _page_image_from_rendered_page(
        page_number=page_index + FIRST_PAGE_NUMBER, rendered_page=rendered_page
    )
    if render_dpi <= settings.page_render_dpi:
        return page_image
    usual_page = _render_page_in_grayscale(
        document=document,
        page_index=page_index,
        render_scale=settings.page_render_dpi / POINTS_PER_INCH,
    )
    ink_bounding_box = _ink_bounding_box(rendered_page)
    if ink_bounding_box is not None:
        # Both images must show the same part of the page, because layout boxes are relative
        # to it. So the crop found on the large rendering is scaled, not found again.
        usual_page = usual_page.crop(
            _scaled_box(box=ink_bounding_box, from_size=rendered_page.size, to_size=usual_page.size)
        )
    return replace(page_image, usual_size_png_bytes=_png_bytes_of(usual_page))


def _scaled_box(
    *, box: tuple[int, int, int, int], from_size: tuple[int, int], to_size: tuple[int, int]
) -> tuple[int, int, int, int]:
    """Scale a box to an image of another size, rounding outwards so it never gets empty."""
    left, top, right, bottom = box
    width_ratio = to_size[0] / from_size[0]
    height_ratio = to_size[1] / from_size[1]
    return (
        math.floor(left * width_ratio),
        math.floor(top * height_ratio),
        math.ceil(right * width_ratio),
        math.ceil(bottom * height_ratio),
    )


def _render_dpi(
    *, document: pypdfium2.PdfDocument, page_index: int, settings: AppSettings
) -> float:
    """The resolution to render the page at `page_index` (counted from 0) with."""
    if not settings.transcription_full_size_images:
        return settings.page_render_dpi
    page = document[page_index]
    try:
        width_points, height_points = page.get_size()
        scan_dpi = max(
            (
                _resolution_of(image)
                # Only images placed on the page itself: one inside a form reports its size
                # without the form's scaling.
                for image in page.get_objects(filter=[FPDF_PAGEOBJ_IMAGE], max_depth=1)
                if isinstance(image, pypdfium2.PdfImage)
                and _width_of(image) >= SCAN_IMAGE_MINIMUM_WIDTH_SHARE * width_points
            ),
            default=0.0,
        )
    finally:
        page.close()
    longest_side_inches = max(width_points, height_points) / POINTS_PER_INCH
    limit_dpi = min(MAXIMUM_SCAN_RENDER_DPI, MAXIMUM_SCAN_RENDER_SIDE_PIXELS / longest_side_inches)
    return max(settings.page_render_dpi, min(scan_dpi, limit_dpi))


def _resolution_of(image: pypdfium2.PdfImage) -> float:
    """The image's pixels per inch as drawn, along its own width, however it is turned."""
    pixel_width, _ = image.get_px_size()
    matrix = image.get_matrix()
    drawn_width_points = math.hypot(matrix.a, matrix.b)
    if drawn_width_points == 0:
        return 0.0
    return pixel_width / drawn_width_points * POINTS_PER_INCH


def _width_of(image: pypdfium2.PdfImage) -> float:
    """How wide the image is drawn on its page, in points."""
    left, _, right, _ = image.get_bounds()
    return right - left


def _render_page_in_grayscale(
    *, document: pypdfium2.PdfDocument, page_index: int, render_scale: float
) -> Image.Image:
    """Render the page at `page_index` (counted from 0) to a grayscale image."""
    page = document[page_index]
    try:
        bitmap = page.render(scale=render_scale, grayscale=True)
        return bitmap.to_pil()
    finally:
        page.close()


def _page_image_from_rendered_page(*, page_number: int, rendered_page: Image.Image) -> PageImage:
    """Crop the rendered page to its ink and encode it as PNG."""
    cropped_page = crop_white_margins(rendered_page)
    return PageImage(
        page_number=page_number,
        png_bytes=_png_bytes_of(cropped_page),
        width_pixels=cropped_page.width,
        height_pixels=cropped_page.height,
    )


def _png_bytes_of(image: Image.Image) -> bytes:
    """Encode the image as PNG. Pillow writes no timestamp, so equal images give equal bytes."""
    buffer = io.BytesIO()
    image.save(buffer, format=PNG_FORMAT)
    return buffer.getvalue()

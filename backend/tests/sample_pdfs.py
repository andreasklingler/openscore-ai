"""PDFs built in memory for tests: no real sheets in the repository."""

import io

from PIL import Image, ImageDraw

# A letter page at 100 DPI.
PAGE_WIDTH_PIXELS = 850
PAGE_HEIGHT_PIXELS = 1100
SAMPLE_PDF_DPI = 100
OVERSIZED_PAGE_DPI = 10
WHITE = 255
BLACK = 0
# The ink on each sample page: a black box, as left, top, right, bottom (inclusive).
INK_BOX = (100, 200, 499, 399)
INK_BOX_WIDTH_PIXELS = 400
INK_BOX_HEIGHT_PIXELS = 200


def blank_page() -> Image.Image:
    return Image.new(mode="L", size=(PAGE_WIDTH_PIXELS, PAGE_HEIGHT_PIXELS), color=WHITE)


def page_with_ink_box() -> Image.Image:
    page = blank_page()
    ImageDraw.Draw(page).rectangle(xy=INK_BOX, fill=BLACK)
    return page


def pdf_from_pages(*, pages: list[Image.Image], dpi: int = SAMPLE_PDF_DPI) -> bytes:
    buffer = io.BytesIO()
    first_page = pages[0]
    first_page.save(
        buffer,
        format="PDF",
        resolution=dpi,
        save_all=True,
        append_images=pages[1:],
    )
    return buffer.getvalue()


def pdf_with_an_oversized_page() -> bytes:
    # 850 pixels at 10 DPI make a page 85 inches wide.
    return pdf_from_pages(pages=[page_with_ink_box()], dpi=OVERSIZED_PAGE_DPI)


def pdf_with_ink_pages(*, page_count: int) -> bytes:
    pages = [page_with_ink_box() for _ in range(page_count)]
    return pdf_from_pages(pages=pages)


def pdf_without_pages() -> bytes:
    """A valid PDF whose page tree is empty, written by hand: Pillow cannot save zero pages."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [] /Count 0 >>",
    ]
    content = b"%PDF-1.4\n"
    object_offsets: list[int] = []
    for object_number, object_body in enumerate(objects, start=1):
        object_offsets.append(len(content))
        content += b"%d 0 obj " % object_number + object_body + b" endobj\n"
    cross_reference_offset = len(content)
    content += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for object_offset in object_offsets:
        content += b"%010d 00000 n \n" % object_offset
    content += b"trailer << /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    content += b"startxref\n%d\n%%%%EOF\n" % cross_reference_offset
    return content


def pdf_with_a_turned_scan(*, scan_dpi: int) -> bytes:
    """One letter page showing a black scan placed a quarter turn round, as some scanners do."""
    page_width_points, page_height_points = 612, 792
    # The scan's own width runs up the page, so it is as wide as the page is high.
    pixel_width = page_height_points * scan_dpi // 72
    pixel_height = page_width_points * scan_dpi // 72
    pixels = bytes(pixel_width * pixel_height)
    content = f"q 0 {page_height_points} -{page_width_points} 0 {page_width_points} 0 cm /S Do Q"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width_points} {page_height_points}]"
        " /Resources << /XObject << /S 4 0 R >> >> /Contents 5 0 R >>".encode(),
        f"<< /Type /XObject /Subtype /Image /Width {pixel_width} /Height {pixel_height}"
        f" /ColorSpace /DeviceGray /BitsPerComponent 8 /Length {len(pixels)} >>\nstream\n".encode()
        + pixels
        + b"\nendstream",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream".encode(),
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    table_start = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    pdf += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    pdf += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{table_start}\n%%EOF"
    ).encode()
    return bytes(pdf)

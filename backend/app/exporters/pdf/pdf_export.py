"""PDF export: a MusicXML score engraved on A4 pages.

Verovio draws each page as SVG, the same engraver the review screen uses in the browser, and
Typst places the drawings on the pages of one PDF, which stays vector graphics. Both install
as ready-made packages, and Typst brings the text font, so no system library or font is needed.
"""

import threading
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from importlib.resources import files

import typst
import verovio

from app.domain.score.basics.element_id import ElementId
from app.exporters.pdf.page_turns import (
    layout_of_svg_pages,
    layout_with_calm_turns,
    musicxml_with_breaks,
)

# Verovio counts in tenths of a millimetre, so this is an A4 page.
A4_ENGRAVING_OPTIONS: dict[str, str | int | bool] = {
    "pageWidth": 2100,
    "pageHeight": 2970,
    "breaks": "auto",
    "footer": "none",
    # A system taller than the page, e.g. with very many parts, is drawn smaller, not cut off.
    "shrinkToFit": True,
}
# Break systems and pages only where the file says so.
ENCODED_BREAKS_OPTIONS = {**A4_ENGRAVING_OPTIONS, "breaks": "encoded"}
# Verovio's music font. It loads it on its own only in the thread that imported the package.
VEROVIO_DATA_DIRECTORY = str(files("verovio") / "data")
# Typst recognises the main file of a mapping by this name.
PDF_DOCUMENT_FILE_NAME = "main.typ"
PAGE_SETUP = '#set page(paper: "a4", margin: 0pt)\n'
PAGE_BREAK = "\n#pagebreak()\n"

# Verovio keeps shared state in its C++ library, and the API runs exports in several threads.
_VEROVIO_LOCK = threading.Lock()


class PdfEngravingError(RuntimeError):
    """Verovio could not read the MusicXML of a score (a bug, not a user error)."""


def pdf_from_musicxml(musicxml: bytes) -> bytes:
    """Engrave a MusicXML score as a PDF with A4 pages.

    Args:
        musicxml: The score as uncompressed MusicXML.

    Returns:
        The PDF file's bytes.

    Raises:
        PdfEngravingError: If Verovio cannot read the MusicXML.
    """
    svg_pages = _engrave_svg_pages(musicxml)
    return _pdf_from_svg_pages(svg_pages)


def pdf_with_calm_turns_from_musicxml(
    *, musicxml: bytes, calm_ids: AbstractSet[ElementId]
) -> bytes:
    """Engrave a MusicXML score as a PDF whose pages turn at a rest where possible.

    Args:
        musicxml: The score as uncompressed MusicXML, with our measure ids.
        calm_ids: The measures a new page may start with.

    Returns:
        The PDF file's bytes.

    Raises:
        PdfEngravingError: If Verovio cannot read the MusicXML.
    """
    svg_pages = _engrave_svg_pages(musicxml)
    layout = layout_of_svg_pages(svg_pages)
    calm_layout = layout_with_calm_turns(layout=layout, calm_ids=calm_ids)
    if calm_layout != layout:
        calm_musicxml = musicxml_with_breaks(musicxml=musicxml, layout=calm_layout)
        svg_pages = _engrave_svg_pages(calm_musicxml, options=ENCODED_BREAKS_OPTIONS)
    return _pdf_from_svg_pages(svg_pages)


def _engrave_svg_pages(
    musicxml: bytes, *, options: Mapping[str, str | int | bool] = A4_ENGRAVING_OPTIONS
) -> tuple[str, ...]:
    """Draw the score with Verovio, one SVG document per page."""
    with _VEROVIO_LOCK:
        # Verovio's log could repeat texts of the sheet, which must not reach our logs.
        verovio.enableLog(verovio.LOG_OFF)
        toolkit = verovio.toolkit()
        toolkit.setResourcePath(VEROVIO_DATA_DIRECTORY)
        toolkit.setOptions(dict(options))
        is_loaded = toolkit.loadData(musicxml.decode("utf-8"))
        if not is_loaded:
            raise PdfEngravingError("Verovio could not read the MusicXML of the score.")
        page_numbers = range(1, toolkit.getPageCount() + 1)
        return tuple(toolkit.renderToSVG(page_number) for page_number in page_numbers)


def _pdf_from_svg_pages(svg_pages: tuple[str, ...]) -> bytes:
    """Put each SVG drawing on its own A4 page of one PDF."""
    drawings = {
        f"page-{page_number}.svg": svg_page.encode("utf-8")
        for page_number, svg_page in enumerate(svg_pages, start=1)
    }
    page_images = [
        f'#image("{file_name}", width: 100%, height: 100%, fit: "contain")'
        for file_name in drawings
    ]
    document = PAGE_SETUP + PAGE_BREAK.join(page_images)
    typst_files = {PDF_DOCUMENT_FILE_NAME: document.encode("utf-8"), **drawings}
    # Without system fonts the PDF looks the same on every computer.
    # Typst takes a mapping of file names to contents, but its type hints leave that out.
    return typst.compile(
        typst_files,  # pyright: ignore[reportArgumentType]
        format="pdf",
        ignore_system_fonts=True,
    )

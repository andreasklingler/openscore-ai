"""The PDF export: A4 pages that hold the whole score."""

from collections.abc import Iterator
from dataclasses import dataclass, replace

import pypdfium2
import pytest
from PIL import ImageOps

from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.exporters.notation.music21_export import (
    musicxml_for_engraving_from_score,
)
from app.exporters.pdf.pdf_export import (
    PdfEngravingError,
    pdf_from_musicxml,
)
from tests.unit.exporters.score_builders import C4, E4, measure_of, note_of

A4_SIZE_IN_POINTS = (595, 842)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadPage:
    size: tuple[int, int]
    text: str
    ink_box: tuple[int, int, int, int] | None


def read_pages(pdf_bytes: bytes) -> Iterator[ReadPage]:
    """Read each page's size, text and the box around everything drawn on it."""
    document = pypdfium2.PdfDocument(pdf_bytes)
    for page_index in range(len(document)):
        page = document[page_index]
        width, height = page.get_size()
        image = page.render(scale=1, grayscale=True).to_pil()
        yield ReadPage(
            size=(round(width), round(height)),
            text=page.get_textpage().get_text_range(),
            ink_box=ImageOps.invert(image).getbbox(),
        )
    document.close()


def part_of(*, part_number: int, measure_count: int) -> Part:
    """A part `Line <number>` with two voices on its staff."""
    part_id = f"P{part_number}"
    measures: list[Measure] = []
    for index in range(measure_count):
        high_notes = tuple(
            note_of(element_id=f"{part_id}-m{index}-v1-e{beat}", pitch=E4) for beat in range(4)
        )
        low_notes = tuple(
            note_of(element_id=f"{part_id}-m{index}-v2-e{beat}", pitch=C4) for beat in range(4)
        )
        measure = replace(
            measure_of(index=index, events=high_notes),
            element_id=element_id_from_text(f"{part_id}-m{index}"),
            voices=(
                Voice(voice_number=1, events=high_notes),
                Voice(voice_number=2, events=low_notes),
            ),
        )
        measures.append(measure)
    return Part(
        element_id=element_id_from_text(part_id),
        name=f"Line {part_number}",
        measures=tuple(measures),
    )


def score_of_parts(*, part_count: int, measure_count: int) -> Score:
    parts = tuple(
        part_of(part_number=number, measure_count=measure_count)
        for number in range(1, part_count + 1)
    )
    return Score(
        title="Über den Wölkchen, Łódź", composer="J. Müller", date_text="1891", parts=parts
    )


def assert_nothing_reaches_the_page_edge(page: ReadPage) -> None:
    assert page.ink_box is not None
    left, top, right, bottom = page.ink_box
    width, height = A4_SIZE_IN_POINTS
    assert left > 0
    assert top > 0
    assert right < width
    assert bottom < height


def test_long_score_fills_several_a4_pages_without_clipping() -> None:
    score = score_of_parts(part_count=4, measure_count=60)

    pages = list(read_pages(pdf_from_musicxml(musicxml_for_engraving_from_score(score))))

    assert len(pages) > 1
    for page in pages:
        assert page.size == A4_SIZE_IN_POINTS
        assert_nothing_reaches_the_page_edge(page)


def test_first_page_shows_title_composer_and_part_names() -> None:
    score = score_of_parts(part_count=2, measure_count=2)

    first_page = next(read_pages(pdf_from_musicxml(musicxml_for_engraving_from_score(score))))

    assert "Über den Wölkchen, Łódź" in first_page.text
    assert "J. Müller" in first_page.text
    assert "1891" in first_page.text
    assert "Line 1" in first_page.text
    assert "Line 2" in first_page.text


@pytest.mark.parametrize("part_count", [1, 30])
def test_system_of_any_height_stays_on_the_page(part_count: int) -> None:
    score = score_of_parts(part_count=part_count, measure_count=2)

    pages = list(read_pages(pdf_from_musicxml(musicxml_for_engraving_from_score(score))))

    assert len(pages) == 1
    assert f"Line {part_count}" in pages[0].text
    assert_nothing_reaches_the_page_edge(pages[0])


def test_long_title_and_composer_are_wrapped_onto_the_page() -> None:
    title = "Es ist ein Ros entsprungen, " * 6
    composer = "Michael Praetorius (1571-1621) und viele weitere Bearbeiter " * 2
    score = replace(score_of_parts(part_count=1, measure_count=2), title=title, composer=composer)

    page = next(read_pages(pdf_from_musicxml(musicxml_for_engraving_from_score(score))))

    assert page.text.count("Praetorius") == 2
    assert_nothing_reaches_the_page_edge(page)


def test_unreadable_musicxml_is_an_error() -> None:
    with pytest.raises(PdfEngravingError):
        pdf_from_musicxml(b"not a score")

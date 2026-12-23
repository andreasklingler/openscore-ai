from app.domain.sheet.page_images import PageImage
from app.services.page_layout_finding import find_page_layout
from tests.unit.imaging.synthetic_pages import DrawnStaff, blank_page, draw_staff, png_of


def test_the_layout_is_found_on_the_usual_size_image_where_there_is_one() -> None:
    page_with_staff = blank_page()
    draw_staff(page=page_with_staff, staff=DrawnStaff(top_line_y=200))
    page_image = PageImage(
        page_number=1,
        png_bytes=png_of(blank_page()),
        width_pixels=1200,
        height_pixels=600,
        usual_size_png_bytes=png_of(page_with_staff),
    )

    layout = find_page_layout(page_image)

    assert layout is not None
    assert len(layout.systems) == 1

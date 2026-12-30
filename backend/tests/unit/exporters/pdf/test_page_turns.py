"""Where the pages of a voice sheet break."""

from app.domain.score.basics.element_id import element_id_from_text
from app.exporters.pdf.page_turns import PageLayout, layout_with_calm_turns

SYSTEMS = tuple(element_id_from_text(f"m{number}") for number in range(14))


def test_a_page_ends_early_so_that_it_is_turned_at_a_rest() -> None:
    layout = PageLayout(pages=(SYSTEMS[:6], SYSTEMS[6:12], SYSTEMS[12:]))

    calm_layout = layout_with_calm_turns(layout=layout, calm_ids={SYSTEMS[5]})

    assert calm_layout.pages == (SYSTEMS[:5], SYSTEMS[5:11], SYSTEMS[11:])


def test_pages_stay_as_they_are_if_reaching_a_rest_would_need_another_page() -> None:
    layout = PageLayout(pages=(SYSTEMS[:6], SYSTEMS[6:12]))

    calm_layout = layout_with_calm_turns(layout=layout, calm_ids={SYSTEMS[5]})

    assert calm_layout == layout


def test_without_a_rest_the_pages_stay_as_the_engraver_laid_them_out() -> None:
    layout = PageLayout(pages=(SYSTEMS[:6], SYSTEMS[6:13], SYSTEMS[13:]))

    calm_layout = layout_with_calm_turns(layout=layout, calm_ids=set())

    assert calm_layout == layout

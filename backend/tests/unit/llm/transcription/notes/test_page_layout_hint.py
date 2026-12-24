import pytest

from app.domain.sheet.layout import (
    PageLayout,
)
from app.llm.transcription.notes.page_layout_hint import (
    voiced_layout_hint_from_page_layout,
    voiced_layout_hint_hash,
)
from tests.unit.llm.transcription.sample_layouts import page_layout_with_staff_counts

LAYOUT_WITHOUT_SYSTEMS = PageLayout(systems=())


def test_hint_states_each_system_with_its_staff_count() -> None:
    layout_hint = voiced_layout_hint_from_page_layout(
        page_layout=page_layout_with_staff_counts(4, 1)
    )

    assert layout_hint == "## Layout of this page\n\n- System 1: 4 staves\n- System 2: 1 staff"


@pytest.mark.parametrize("page_layout", [None, LAYOUT_WITHOUT_SYSTEMS])
def test_without_a_usable_layout_there_is_no_hint_and_no_hash(
    page_layout: PageLayout | None,
) -> None:
    assert voiced_layout_hint_from_page_layout(page_layout=page_layout) is None
    assert voiced_layout_hint_hash(page_layout=page_layout) is None


def test_another_staff_count_gives_another_hash() -> None:
    hash_of_four_staves = voiced_layout_hint_hash(page_layout=page_layout_with_staff_counts(4, 4))
    hash_of_uneven_staves = voiced_layout_hint_hash(page_layout=page_layout_with_staff_counts(4, 3))

    assert hash_of_four_staves != hash_of_uneven_staves


def test_moved_boxes_keep_the_hash_because_they_are_not_sent() -> None:
    page_layout = page_layout_with_staff_counts(2, 2, left_edge=0.1)
    moved_page_layout = page_layout_with_staff_counts(2, 2, left_edge=0.2)

    assert page_layout != moved_page_layout
    assert voiced_layout_hint_hash(page_layout=page_layout) == voiced_layout_hint_hash(
        page_layout=moved_page_layout
    )

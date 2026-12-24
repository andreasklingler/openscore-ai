from app.domain.assembly.score_metadata import (
    ScoreMetadata,
    score_metadata_from_page_output,
)
from app.domain.sheet.pages import (
    MultiStaffPage,
    PageMetadata,
)


def _page_with_metadata(*, page_number: int, metadata: PageMetadata) -> MultiStaffPage:
    return MultiStaffPage(page_number=page_number, metadata=metadata, systems=())


def test_each_metadata_field_comes_from_the_lowest_page_that_prints_it() -> None:
    first_page = _page_with_metadata(page_number=1, metadata=PageMetadata(title="Kyrie"))
    second_page = _page_with_metadata(
        page_number=2, metadata=PageMetadata(title="Gloria", composer="A. Composer")
    )

    metadata = score_metadata_from_page_output([second_page, first_page])

    assert metadata == ScoreMetadata(title="Kyrie", composer="A. Composer", date_text=None)


def test_empty_metadata_text_counts_as_not_printed() -> None:
    first_page = _page_with_metadata(page_number=1, metadata=PageMetadata(title=""))
    second_page = _page_with_metadata(page_number=2, metadata=PageMetadata(title="Kyrie"))

    metadata = score_metadata_from_page_output([first_page, second_page])

    assert metadata.title == "Kyrie"

from app.domain.placement.part_mapping import PartMatch
from app.domain.placement.suggestion import PageKind, PageSuggestion, suggest_placement
from app.domain.score.basics.element_id import ElementId
from tests.unit.domain.placement.sample_scans import Bar, score_of_parts

FOUR_BARS = (Bar(steps="CDE"), Bar(steps="FGA"), Bar(steps="BCD"), Bar(steps="EFG"))


def test_a_page_with_bars_the_score_has_is_a_better_version_of_them() -> None:
    score = score_of_parts(FOUR_BARS)
    one_note_misread = score_of_parts((Bar(steps="FGB"), Bar(steps="BCD")))

    suggestion = suggest_placement(score=score, scan_score=one_note_misread)

    assert suggestion.pages == (
        PageSuggestion(page_number=1, kind=PageKind.BETTER_VERSION, first_bar_index=1, bar_count=2),
    )


def test_a_page_with_other_bars_goes_after_the_last_bar() -> None:
    score = score_of_parts(FOUR_BARS)
    other_bars = score_of_parts((Bar(steps="GGG"), Bar(steps="AAA")))

    (page,) = suggest_placement(score=score, scan_score=other_bars).pages

    assert (page.kind, page.first_bar_index) == (PageKind.FURTHER_BARS, 4)


def test_a_printed_bar_number_says_where_further_bars_go() -> None:
    score = score_of_parts(FOUR_BARS)
    missing_bars = score_of_parts((Bar(steps="GGG", printed_number="3"),))

    (page,) = suggest_placement(score=score, scan_score=missing_bars).pages

    assert page.first_bar_index == 2


def test_a_second_page_of_further_bars_follows_the_first() -> None:
    score = score_of_parts(FOUR_BARS)
    two_pages = score_of_parts(
        (Bar(steps="GGG", printed_number="3"), Bar(steps="AAA", page_number=2))
    )

    pages = suggest_placement(score=score, scan_score=two_pages).pages

    assert [page.first_bar_index for page in pages] == [2, 3]


def test_one_part_of_several_is_a_part_sheet_of_the_closest_part() -> None:
    low_bars = (Bar(steps="AAA"), Bar(steps="BBB"))
    score = score_of_parts(FOUR_BARS[:2], low_bars)

    suggestion = suggest_placement(score=score, scan_score=score_of_parts(low_bars))

    assert suggestion.part_matches == (
        PartMatch(scan_part_id=ElementId("P1"), score_part_id=ElementId("P2")),
    )
    assert suggestion.pages[0].kind is PageKind.PART_SHEET


def test_a_scan_with_some_of_the_parts_is_not_sure() -> None:
    score = score_of_parts(FOUR_BARS, FOUR_BARS, FOUR_BARS)

    suggestion = suggest_placement(score=score, scan_score=score_of_parts(FOUR_BARS, FOUR_BARS))

    assert suggestion.part_matches == ()
    assert suggestion.pages[0].kind is PageKind.NOT_SURE

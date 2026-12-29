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


def test_a_second_page_of_further_bars_goes_to_the_same_place() -> None:
    score = score_of_parts(FOUR_BARS)
    two_pages = score_of_parts(
        (Bar(steps="GGG", printed_number="3"), Bar(steps="AAA", page_number=2))
    )

    pages = suggest_placement(score=score, scan_score=two_pages).pages

    assert [page.first_bar_index for page in pages] == [2, 2]


def test_one_part_of_several_is_a_part_sheet_of_the_closest_part() -> None:
    low_bars = (Bar(steps="AAA"), Bar(steps="BBB"))
    score = score_of_parts(FOUR_BARS[:2], low_bars)

    suggestion = suggest_placement(score=score, scan_score=score_of_parts(low_bars))

    assert suggestion.part_matches == (
        PartMatch(scan_part_id=ElementId("P1"), score_part_id=ElementId("P2")),
    )
    assert suggestion.is_part_sheet


def test_a_scan_with_some_of_the_parts_is_not_sure() -> None:
    score = score_of_parts(FOUR_BARS, FOUR_BARS, FOUR_BARS)

    suggestion = suggest_placement(score=score, scan_score=score_of_parts(FOUR_BARS, FOUR_BARS))

    assert suggestion.part_matches == ()
    assert suggestion.pages[0].kind is PageKind.NOT_SURE


def test_a_page_running_past_the_last_bar_is_still_a_better_version() -> None:
    score = score_of_parts(FOUR_BARS)
    one_bar_more = score_of_parts((*FOUR_BARS[2:], Bar(steps="GGG")))

    (page,) = suggest_placement(score=score, scan_score=one_bar_more).pages

    assert (page.kind, page.first_bar_index) == (PageKind.BETTER_VERSION, 2)


def test_repeated_music_is_placed_after_the_page_before() -> None:
    repeated = (*FOUR_BARS[:2], *FOUR_BARS[:2])
    two_pages = (*FOUR_BARS[:2], Bar(steps="CDE", page_number=2), Bar(steps="FGA", page_number=2))

    pages = suggest_placement(
        score=score_of_parts(repeated), scan_score=score_of_parts(two_pages)
    ).pages

    assert [page.first_bar_index for page in pages] == [0, 2]


def test_a_part_two_voices_sing_alike_cannot_be_told() -> None:
    score = score_of_parts(FOUR_BARS, FOUR_BARS)

    suggestion = suggest_placement(score=score, scan_score=score_of_parts(FOUR_BARS))

    assert suggestion.part_matches == ()


def test_bar_numbers_are_counted_on_from_the_last_printed_one() -> None:
    excerpt = (
        Bar(steps="CDE", printed_number="20"),
        Bar(steps="FGA"),
        Bar(steps="BCD"),
        Bar(steps="EFG", printed_number="30"),
    )
    missing_bar = score_of_parts((Bar(steps="GGG", printed_number="21"),))

    (page,) = suggest_placement(score=score_of_parts(excerpt), scan_score=missing_bar).pages

    assert page.first_bar_index == 1


def test_a_page_after_one_running_past_the_end_goes_after_the_last_bar() -> None:
    two_pages = (*FOUR_BARS[2:], Bar(steps="GGG"), Bar(steps="AAA", page_number=2))

    pages = suggest_placement(
        score=score_of_parts(FOUR_BARS), scan_score=score_of_parts(two_pages)
    ).pages

    assert [page.first_bar_index for page in pages] == [2, 4]


def test_bar_numbers_printed_at_another_part_count_for_a_part_sheet() -> None:
    top = (
        Bar(steps="CDE", printed_number="9"),
        Bar(steps="FGA"),
        Bar(steps="BCD"),
    )
    low = (Bar(steps="AAA"), Bar(steps="BBB"), Bar(steps="CCC"))
    sheet = (Bar(steps="GGG", printed_number="10"), Bar(steps="CCC", page_number=2))

    suggestion = suggest_placement(score=score_of_parts(top, low), scan_score=score_of_parts(sheet))

    assert suggestion.pages[0].first_bar_index == 1

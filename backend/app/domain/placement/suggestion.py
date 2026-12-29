"""Suggest what each page of a newly read scan is, and which bars it covers."""

from dataclasses import dataclass
from enum import StrEnum
from itertools import groupby

from app.domain.placement.bar_tokens import bar_tokens, common_count
from app.domain.placement.part_mapping import PartMatch, part_matches
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score

# A page is a better version of bars if at least this share of its bars matches them.
_SHARE_OF_MATCHING_BARS = 0.6
# A bar matches if the two have at least this share of their notes in common.
_SHARE_OF_COMMON_NOTES = 0.6


class PageKind(StrEnum):
    """What a page of a scan is."""

    BETTER_VERSION = "better_version"
    """It shows bars the score already has."""
    FURTHER_BARS = "further_bars"
    """It shows bars the score does not have."""
    NOT_SURE = "not_sure"


@dataclass(frozen=True, slots=True, kw_only=True)
class PageSuggestion:
    """What one page of a scan probably is.

    Attributes:
        page_number: The page within the scan, from 1.
        kind: What it shows.
        first_bar_index: The score bar, from 0, that the page's first bar replaces or is
            inserted before. The number of bars in the score means after the last one. It
            counts in the score as it is, before any page is added.
        bar_count: The bars on the page.
    """

    page_number: int
    kind: PageKind
    first_bar_index: int
    bar_count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanSuggestion:
    """What a scan probably is: which parts it has, and what each of its pages shows."""

    part_matches: tuple[PartMatch, ...]
    """Empty if it cannot be told which parts the scan has."""
    is_part_sheet: bool
    """Whether it shows one part of a score with several."""
    pages: tuple[PageSuggestion, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _ScanBar:
    """One bar of the scan in every part it has."""

    page_number: int
    measures: tuple[Measure, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _SearchedScore:
    """The score as the pages are looked for in it."""

    bars: list[tuple[Measure, ...]]
    """Every bar in the parts the scan has."""
    bar_numbers: list[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Place:
    """A start in the score and how well a page matches from there."""

    first_bar_index: int
    matching_count: int
    shared_note_count: int


def suggest_placement(*, score: Score, scan_score: Score) -> ScanSuggestion:
    """What to do with each page of a scan of the score's piece."""
    matches = part_matches(score=score, scan_score=scan_score)
    pages = _pages_of(scan_score)
    if matches is None:
        score_bar_count = len(score.parts[0].measures)
        unknown_pages = tuple(
            PageSuggestion(
                page_number=page_bars[0].page_number,
                kind=PageKind.NOT_SURE,
                first_bar_index=score_bar_count,
                bar_count=len(page_bars),
            )
            for page_bars in pages
        )
        return ScanSuggestion(part_matches=(), is_part_sheet=False, pages=unknown_pages)
    score_bars = _score_bars(score=score, matches=matches)
    # A number may be printed at a part the scan does not have.
    bar_numbers = _bar_numbers(list(zip(*(part.measures for part in score.parts), strict=True)))
    searched = _SearchedScore(bars=score_bars, bar_numbers=bar_numbers)
    return ScanSuggestion(
        part_matches=matches,
        is_part_sheet=len(matches) == 1 and len(score.parts) > 1,
        pages=_suggestions_for_pages(score=searched, pages=pages),
    )


def _pages_of(scan_score: Score) -> list[tuple[_ScanBar, ...]]:
    """The bars of the scan, page by page."""
    columns = zip(*(part.measures for part in scan_score.parts), strict=True)
    scan_bars = [
        _ScanBar(page_number=measures[0].provenance.page_number, measures=measures)
        for measures in columns
    ]
    return [tuple(bars) for _, bars in groupby(scan_bars, key=lambda bar: bar.page_number)]


def _score_bars(*, score: Score, matches: tuple[PartMatch, ...]) -> list[tuple[Measure, ...]]:
    """The score's bars in the parts the scan has, in the scan's part order."""
    parts_by_id = {part.element_id: part for part in score.parts}
    matched_parts = [parts_by_id[match.score_part_id] for match in matches]
    return list(zip(*(part.measures for part in matched_parts), strict=True))


def _suggestions_for_pages(
    *, score: _SearchedScore, pages: list[tuple[_ScanBar, ...]]
) -> tuple[PageSuggestion, ...]:
    """One suggestion per page; each page is looked for after the one before it first."""
    suggestions: list[PageSuggestion] = []
    previous_end: int | None = None
    for page_bars in pages:
        suggestion = _suggestion_for_page(
            score=score, page_bars=page_bars, previous_end=previous_end
        )
        suggestions.append(suggestion)
        # Further bars take up no bars of the score as it is.
        previous_end = suggestion.first_bar_index
        if suggestion.kind is PageKind.BETTER_VERSION:
            # A better version may run past the last bar.
            previous_end = min(previous_end + suggestion.bar_count, len(score.bars))
    return tuple(suggestions)


def _suggestion_for_page(
    *,
    score: _SearchedScore,
    page_bars: tuple[_ScanBar, ...],
    previous_end: int | None,
) -> PageSuggestion:
    """A better version where enough bars match; otherwise further bars."""
    best = _best_matching_place(
        score_bars=score.bars, page_bars=page_bars, preferred_index=previous_end or 0
    )
    if best.matching_count >= _SHARE_OF_MATCHING_BARS * len(page_bars):
        kind, first_bar_index = PageKind.BETTER_VERSION, best.first_bar_index
    else:
        kind = PageKind.FURTHER_BARS
        first_bar_index = _place_of_further_bars(
            score=score, page_bars=page_bars, previous_end=previous_end
        )
    return PageSuggestion(
        page_number=page_bars[0].page_number,
        kind=kind,
        first_bar_index=first_bar_index,
        bar_count=len(page_bars),
    )


def _best_matching_place(
    *,
    score_bars: list[tuple[Measure, ...]],
    page_bars: tuple[_ScanBar, ...],
    preferred_index: int,
) -> _Place:
    """Where the most bars of the page match; the page may run past the last bar.

    Of places with as many matching bars, the one sharing the most notes wins. Repeated music
    matches in several places alike: then the first one from `preferred_index` on wins.
    """
    all_indices = range(len(score_bars))
    indices_in_order_of_preference = [
        *all_indices[preferred_index:],
        *all_indices[:preferred_index],
    ]
    places = [
        _place_at(score_bars=score_bars, page_bars=page_bars, first_bar_index=index)
        for index in indices_in_order_of_preference
    ]
    return max(places, key=lambda place: (place.matching_count, place.shared_note_count))


def _place_at(
    *,
    score_bars: list[tuple[Measure, ...]],
    page_bars: tuple[_ScanBar, ...],
    first_bar_index: int,
) -> _Place:
    """How the page matches the score bars from `first_bar_index` on, bar by bar."""
    matching_count = 0
    shared_note_count = 0
    for score_bar, scan_bar in zip(score_bars[first_bar_index:], page_bars, strict=False):
        score_tokens = _tokens_of_bar(score_bar)
        scan_tokens = _tokens_of_bar(scan_bar.measures)
        shared_count = common_count(first=score_tokens, second=scan_tokens)
        shared_note_count += shared_count
        if _is_same_music(
            score_tokens=score_tokens, scan_tokens=scan_tokens, shared_count=shared_count
        ):
            matching_count += 1
    return _Place(
        first_bar_index=first_bar_index,
        matching_count=matching_count,
        shared_note_count=shared_note_count,
    )


def _is_same_music(
    *, score_tokens: tuple[str, ...], scan_tokens: tuple[str, ...], shared_count: int
) -> bool:
    """Two bars are the same music if they share at least 6 in 10 notes and rests."""
    longest_count = max(len(score_tokens), len(scan_tokens))
    return shared_count >= _SHARE_OF_COMMON_NOTES * longest_count


def _tokens_of_bar(measures: tuple[Measure, ...]) -> tuple[str, ...]:
    """What one bar says in all of the parts looked at."""
    tokens: list[str] = []
    for measure in measures:
        tokens.extend(bar_tokens(measure))
    return tuple(tokens)


def _place_of_further_bars(
    *, score: _SearchedScore, page_bars: tuple[_ScanBar, ...], previous_end: int | None
) -> int:
    """Where the page's printed bar number says, else after what came before it, else last."""
    first_printed_number = _printed_number(page_bars[0].measures)
    if first_printed_number is None:
        return len(score.bars) if previous_end is None else previous_end
    for index, score_bar_number in enumerate(score.bar_numbers):
        if score_bar_number >= first_printed_number:
            return index
    return len(score.bars)


def _bar_numbers(score_bars: list[tuple[Measure, ...]]) -> list[int]:
    """Every bar's number: the printed one, else one more than the bar before."""
    numbers: list[int] = []
    next_number = 1
    for score_bar in score_bars:
        printed_number = _printed_number(score_bar)
        number = next_number if printed_number is None else printed_number
        numbers.append(number)
        next_number = number + 1
    return numbers


def _printed_number(measures: tuple[Measure, ...]) -> int | None:
    """The bar number printed at any of the parts, if it is a plain number."""
    for measure in measures:
        printed_number = measure.printed_number
        if printed_number is not None and printed_number.isdecimal():
            return int(printed_number)
    return None

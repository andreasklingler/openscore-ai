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
    PART_SHEET = "part_sheet"
    """It shows one part of a score with several."""
    NOT_SURE = "not_sure"


@dataclass(frozen=True, slots=True, kw_only=True)
class PageSuggestion:
    """What one page of a scan probably is.

    Attributes:
        page_number: The page within the scan, from 1.
        kind: What it shows.
        first_bar_index: The score bar, from 0, that the page's first bar replaces or is
            inserted before. The number of bars in the score means after the last one.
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
    pages: tuple[PageSuggestion, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _ScanBar:
    """One bar of the scan in every part it has."""

    page_number: int
    measures: tuple[Measure, ...]


def suggest_placement(*, score: Score, scan_score: Score) -> ScanSuggestion:
    """What to do with each page of a scan of the score's piece."""
    matches = part_matches(score=score, scan_score=scan_score)
    pages = _pages_of(scan_score)
    bar_count = len(score.parts[0].measures)
    if matches is None:
        unknown = tuple(
            PageSuggestion(
                page_number=bars[0].page_number,
                kind=PageKind.NOT_SURE,
                first_bar_index=bar_count,
                bar_count=len(bars),
            )
            for bars in pages
        )
        return ScanSuggestion(part_matches=(), pages=unknown)
    is_part_sheet = len(matches) == 1 and len(score.parts) > 1
    score_bars = _score_bars(score=score, matches=matches)
    suggestions: list[PageSuggestion] = []
    next_index = bar_count
    for bars in pages:
        suggestion = _suggestion_for_page(score_bars=score_bars, bars=bars, next_index=next_index)
        if is_part_sheet:
            suggestion = _as_part_sheet(suggestion)
        suggestions.append(suggestion)
        next_index = suggestion.first_bar_index + suggestion.bar_count
    return ScanSuggestion(part_matches=matches, pages=tuple(suggestions))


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


def _suggestion_for_page(
    *, score_bars: list[tuple[Measure, ...]], bars: tuple[_ScanBar, ...], next_index: int
) -> PageSuggestion:
    """A better version where enough bars match; otherwise further bars."""
    best_index = 0
    best_count = 0
    for first_index in range(len(score_bars) - len(bars) + 1):
        matching_count = _matching_bar_count(score_bars=score_bars[first_index:], bars=bars)
        if matching_count > best_count:
            best_index = first_index
            best_count = matching_count
    if best_count >= _SHARE_OF_MATCHING_BARS * len(bars):
        kind, first_bar_index = PageKind.BETTER_VERSION, best_index
    else:
        kind = PageKind.FURTHER_BARS
        first_bar_index = _place_of_further_bars(
            score_bars=score_bars, first_bar=bars[0], next_index=next_index
        )
    return PageSuggestion(
        page_number=bars[0].page_number,
        kind=kind,
        first_bar_index=first_bar_index,
        bar_count=len(bars),
    )


def _matching_bar_count(
    *, score_bars: list[tuple[Measure, ...]], bars: tuple[_ScanBar, ...]
) -> int:
    """How many bars of the page match the score bar at the same distance from the start."""
    matching_count = 0
    for score_bar, scan_bar in zip(score_bars, bars, strict=False):
        if _is_same_music(score_bar=score_bar, scan_bar=scan_bar):
            matching_count += 1
    return matching_count


def _is_same_music(*, score_bar: tuple[Measure, ...], scan_bar: _ScanBar) -> bool:
    score_tokens = tuple(token for measure in score_bar for token in bar_tokens(measure))
    scan_tokens = tuple(token for measure in scan_bar.measures for token in bar_tokens(measure))
    longest = max(len(score_tokens), len(scan_tokens))
    common = common_count(first=score_tokens, second=scan_tokens)
    return common >= _SHARE_OF_COMMON_NOTES * longest


def _place_of_further_bars(
    *, score_bars: list[tuple[Measure, ...]], first_bar: _ScanBar, next_index: int
) -> int:
    """Where the page's printed bar number says, else after what came before it."""
    printed_number = first_bar.measures[0].printed_number
    if printed_number is None or not printed_number.isdecimal():
        return min(next_index, len(score_bars))
    for index, score_bar in enumerate(score_bars):
        score_number = score_bar[0].printed_number or str(index + 1)
        if score_number.isdecimal() and int(score_number) >= int(printed_number):
            return index
    return len(score_bars)


def _as_part_sheet(suggestion: PageSuggestion) -> PageSuggestion:
    return PageSuggestion(
        page_number=suggestion.page_number,
        kind=PageKind.PART_SHEET,
        first_bar_index=suggestion.first_bar_index,
        bar_count=suggestion.bar_count,
    )

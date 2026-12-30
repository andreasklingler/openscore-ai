"""Check: a slur or hairpin must have both ends, and start before it ends.

The export leaves out a slur or hairpin without both ends, so without this check it would
vanish unnoticed.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal, assert_never

from app.domain.review.model.issue_id import issue_id_for_element
from app.domain.review.model.issues import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.basics.check_context import CheckContext, PartViews
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.score_position import ScorePosition
from app.domain.score.marks.spanners import (
    Spanner,
    SpannerEndKind,
    SpannerKind,
    UnpairedSpannerEnd,
)
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.views.timed_events import TimedEvent

SPANNER_ENDS_CHECK_NAME = "spanner_ends"
_JOINING_SPANNER_KINDS: dict[SpannerEndKind, frozenset[SpannerKind]] = {
    SpannerEndKind.SLUR_START: frozenset({SpannerKind.SLUR}),
    SpannerEndKind.SLUR_END: frozenset({SpannerKind.SLUR}),
    SpannerEndKind.CRESCENDO_START: frozenset({SpannerKind.CRESCENDO}),
    SpannerEndKind.DIMINUENDO_START: frozenset({SpannerKind.DIMINUENDO}),
    SpannerEndKind.HAIRPIN_END: frozenset({SpannerKind.CRESCENDO, SpannerKind.DIMINUENDO}),
}
_START_KINDS = frozenset(
    {
        SpannerEndKind.SLUR_START,
        SpannerEndKind.CRESCENDO_START,
        SpannerEndKind.DIMINUENDO_START,
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _ElementPlace:
    """Where a note or rest is: on which page and at which time."""

    element_id: ElementId
    page_number: int
    position: ScorePosition


def check_spanner_ends(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find slurs and hairpins that miss an end or run backwards.

    An end read without its partner is not reported when the partner may be on a page that
    could not be read. A spanner that lost both ends is not reported, because there is no note
    to show it at. No fix is suggested.

    Args:
        context: The score, settings and views to check.

    Returns:
        One element issue per broken spanner or unpaired end, on a note that is there.
    """
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        places = _places_by_element_id(part_views)
        issues.extend(_broken_spanner_issues(part_views=part_views, places=places))
        issues.extend(_unpaired_end_issues(context=context, part_views=part_views, places=places))
    return tuple(issues)


def _broken_spanner_issues(
    *, part_views: PartViews, places: dict[ElementId, _ElementPlace]
) -> Iterator[ReviewIssue]:
    """A slur or hairpin is broken if it ends before it starts, or has only one end left."""
    for spanner in part_views.part.spanners:
        start = places.get(spanner.start_element_id)
        end = places.get(spanner.end_element_id)
        if start is not None and end is not None:
            yield from _backwards_issues(spanner=spanner, start=start, end=end)
        elif start is not None:
            yield _missing_end_issue(spanner=spanner, place=start, missing_end="end")
        elif end is not None:
            yield _missing_end_issue(spanner=spanner, place=end, missing_end="start")


def _backwards_issues(
    *, spanner: Spanner, start: _ElementPlace, end: _ElementPlace
) -> Iterator[ReviewIssue]:
    if start.position > end.position:
        message = f"This {spanner.kind.value} ends before it starts."
        yield _spanner_issue(spanner=spanner, place=start, message=message)


def _missing_end_issue(
    *, spanner: Spanner, place: _ElementPlace, missing_end: Literal["start", "end"]
) -> ReviewIssue:
    message = (
        f"The note at the {missing_end} of this {spanner.kind.value} is gone, "
        f"so the {spanner.kind.value} is left out of the export."
    )
    return _spanner_issue(spanner=spanner, place=place, message=message)


def _unpaired_end_issues(
    *, context: CheckContext, part_views: PartViews, places: dict[ElementId, _ElementPlace]
) -> Iterator[ReviewIssue]:
    """An end without a partner is reported, unless the partner may be on a failed page."""
    for unpaired_end in part_views.part.unpaired_spanner_ends:
        place = places.get(unpaired_end.element_id)
        if place is None:
            continue
        partner_page_step = 1 if unpaired_end.kind in _START_KINDS else -1
        is_partner_maybe_missing = (
            place.page_number + partner_page_step in context.failed_page_numbers
        )
        is_joined_by_now = _has_spanner_at(part_views=part_views, unpaired_end=unpaired_end)
        is_explained = is_partner_maybe_missing or is_joined_by_now
        if not is_explained:
            yield _unpaired_end_issue(unpaired_end=unpaired_end, place=place)


def _has_spanner_at(*, part_views: PartViews, unpaired_end: UnpairedSpannerEnd) -> bool:
    """A slur or hairpin the user added gives the lone end its partner."""
    is_start = unpaired_end.kind in _START_KINDS
    for spanner in part_views.part.spanners:
        can_join = spanner.kind in _JOINING_SPANNER_KINDS[unpaired_end.kind]
        end_at_note = spanner.start_element_id if is_start else spanner.end_element_id
        if can_join and end_at_note == unpaired_end.element_id:
            return True
    return False


def _unpaired_end_issue(*, unpaired_end: UnpairedSpannerEnd, place: _ElementPlace) -> ReviewIssue:
    match unpaired_end.kind:
        case SpannerEndKind.SLUR_START:
            message = "A slur starts here, but no end was read."
        case SpannerEndKind.SLUR_END:
            message = "A slur ends here, but no start was read."
        case SpannerEndKind.CRESCENDO_START:
            message = "A crescendo starts here, but no end was read."
        case SpannerEndKind.DIMINUENDO_START:
            message = "A diminuendo starts here, but no end was read."
        case SpannerEndKind.HAIRPIN_END:
            message = "A hairpin ends here, but no start was read."
        case _:
            assert_never(unpaired_end.kind)
    return _element_issue(finding_key=unpaired_end.kind.value, place=place, message=message)


def _places_by_element_id(part_views: PartViews) -> dict[ElementId, _ElementPlace]:
    places: dict[ElementId, _ElementPlace] = {}
    for timed_event in _timed_events(part_views):
        for element in notes_and_rests_of_event(timed_event.event):
            places[element.element_id] = _ElementPlace(
                element_id=element.element_id,
                page_number=element.provenance.page_number,
                position=timed_event.position,
            )
    return places


def _timed_events(part_views: PartViews) -> Iterator[TimedEvent]:
    for voice_line in part_views.voice_lines:
        for voice_in_measure in voice_line.measures:
            yield from voice_in_measure.events


def _spanner_issue(*, spanner: Spanner, place: _ElementPlace, message: str) -> ReviewIssue:
    # Both ends and the kind tell apart several spanners on one note.
    finding_key = f"{spanner.kind.value}-{spanner.start_element_id}-{spanner.end_element_id}"
    return _element_issue(finding_key=finding_key, place=place, message=message)


def _element_issue(*, finding_key: str, place: _ElementPlace, message: str) -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name=SPANNER_ENDS_CHECK_NAME,
        target_id=place.element_id,
        finding_key=finding_key,
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=SPANNER_ENDS_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=place.element_id,
        page_number=place.page_number,
        position=place.position,
        message=message,
        suggested_action=None,
    )

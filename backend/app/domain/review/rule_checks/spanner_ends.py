"""Check: a slur or hairpin must still have both ends, and start before it ends.

The export leaves out a spanner that lost an end, so without this check it would vanish
unnoticed.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from app.domain.review.issue_id import issue_id_for_element
from app.domain.review.issues import IssueLevel, ReviewIssue
from app.domain.review.rule_checks.check_context import CheckContext, PartViews
from app.domain.score.element_id import ElementId
from app.domain.score.events import notes_and_rests_of_event
from app.domain.score.score_position import ScorePosition
from app.domain.score.spanners import Spanner

SPANNER_ENDS_CHECK_NAME = "spanner_ends"


def check_spanner_ends(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find slurs and hairpins that lost an end or run backwards.

    A spanner that lost both ends is not reported, because there is no note to show it at. No
    fix is suggested.

    Args:
        context: The score, settings and views to check.

    Returns:
        One element issue per broken spanner, on an end that is still there.
    """
    return tuple(
        issue for part_views in context.part_views for issue in _issues_of_part(part_views)
    )


def _issues_of_part(part_views: PartViews) -> Iterator[ReviewIssue]:
    places = _places_by_element_id(part_views)
    for spanner in part_views.part.spanners:
        start = places.get(spanner.start_element_id)
        end = places.get(spanner.end_element_id)
        if start is not None and end is not None:
            if start.position > end.position:
                message = f"This {spanner.kind.value} ends before it starts."
                yield _spanner_issue(spanner=spanner, place=start, message=message)
            continue
        remaining_end = start or end
        if remaining_end is None:
            continue
        missing_end = "end" if end is None else "start"
        message = (
            f"The note at the {missing_end} of this {spanner.kind.value} is gone, "
            f"so the {spanner.kind.value} is left out of the export."
        )
        yield _spanner_issue(spanner=spanner, place=remaining_end, message=message)


@dataclass(frozen=True, slots=True, kw_only=True)
class _ElementPlace:
    """Where a note or rest is: on which page and at which time."""

    element_id: ElementId
    page_number: int
    position: ScorePosition


def _places_by_element_id(part_views: PartViews) -> dict[ElementId, _ElementPlace]:
    places: dict[ElementId, _ElementPlace] = {}
    for voice_line in part_views.voice_lines:
        for voice_in_measure in voice_line.measures:
            for timed_event in voice_in_measure.events:
                for element in notes_and_rests_of_event(timed_event.event):
                    places[element.element_id] = _ElementPlace(
                        element_id=element.element_id,
                        page_number=element.provenance.page_number,
                        position=timed_event.position,
                    )
    return places


def _spanner_issue(*, spanner: Spanner, place: _ElementPlace, message: str) -> ReviewIssue:
    # Both ends and the kind tell apart several spanners on one note.
    finding_key = f"{spanner.kind.value}-{spanner.start_element_id}-{spanner.end_element_id}"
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

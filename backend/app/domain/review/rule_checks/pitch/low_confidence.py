"""Check: notes, rests and measures the AI was unsure about."""

from app.domain.review.model.edits import (
    ReplaceEvent,
)
from app.domain.review.model.issue_id import (
    issue_id_for_element,
)
from app.domain.review.model.issues import (
    IssueLevel,
    ReviewIssue,
    SuggestedFix,
)
from app.domain.review.rule_checks.basics.check_context import (
    CheckContext,
    PartViews,
)
from app.domain.review.rule_checks.basics.descriptions import (
    describe_reading,
)
from app.domain.score.basics.provenance import (
    AlternativeReading,
)
from app.domain.score.basics.score_position import (
    MEASURE_START,
    ScorePosition,
)
from app.domain.score.model.events import (
    Event,
    Note,
    Rest,
    alternatives_that_can_replace,
    notes_and_rests_of_event,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.views.timed_events import (
    TimedEvent,
)

LOW_CONFIDENCE_CHECK_NAME = "low_confidence"
LOW_CONFIDENCE_FINDING_KEY = "confidence"


def check_low_confidence(context: CheckContext) -> tuple[ReviewIssue, ...]:
    """Find notes, rests and measures read with a confidence below the threshold.

    A note or rest offers its most likely alternative reading as the fix, if it has one.
    A measure offers no fix; the user checks it by eye.

    Args:
        context: The score, settings and views to check.

    Returns:
        One element issue per unsure event and one measure issue per unsure measure.
    """
    threshold = context.settings.low_confidence_threshold
    issues: list[ReviewIssue] = []
    for part_views in context.part_views:
        unsure_measures = [
            measure
            for measure in part_views.part.measures
            if measure.provenance.confidence < threshold
        ]
        issues.extend(_unsure_measure_issue(measure) for measure in unsure_measures)
        for timed_event in _all_timed_events(part_views):
            issues.extend(
                _unsure_element_issue(element=element, timed_event=timed_event)
                for element in notes_and_rests_of_event(timed_event.event)
                if element.provenance.confidence < threshold
            )
    return tuple(issues)


def _all_timed_events(part_views: PartViews) -> list[TimedEvent]:
    timed_events_of_part: list[TimedEvent] = []
    for voice_line in part_views.voice_lines:
        for voice_in_measure in voice_line.measures:
            timed_events_of_part.extend(voice_in_measure.events)
    return timed_events_of_part


def _unsure_measure_issue(measure: Measure) -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name=LOW_CONFIDENCE_CHECK_NAME,
        target_id=measure.element_id,
        finding_key=LOW_CONFIDENCE_FINDING_KEY,
    )
    measure_start = ScorePosition(measure_index=measure.index, offset=MEASURE_START)
    return ReviewIssue(
        issue_id=issue_id,
        check_name=LOW_CONFIDENCE_CHECK_NAME,
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=measure.provenance.page_number,
        position=measure_start,
        message="This measure was hard to read. Please check its notes and signs.",
    )


def _unsure_element_issue(*, element: Note | Rest, timed_event: TimedEvent) -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name=LOW_CONFIDENCE_CHECK_NAME,
        target_id=element.element_id,
        finding_key=LOW_CONFIDENCE_FINDING_KEY,
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name=LOW_CONFIDENCE_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=element.element_id,
        page_number=element.provenance.page_number,
        position=timed_event.position,
        message="This note or rest was hard to read. Please check it.",
        suggested_action=_fix_with_best_alternative(element=element, event=timed_event.event),
    )


def _fix_with_best_alternative(*, element: Note | Rest, event: Event) -> SuggestedFix | None:
    """Offer the alternative reading the AI found most likely; the first one wins a tie."""
    alternative_readings = alternatives_that_can_replace(element=element, event=event)
    if len(alternative_readings) == 0:
        return None
    best_alternative = max(alternative_readings, key=_confidence_of_alternative)
    replacement = best_alternative.reading
    edit = ReplaceEvent(element_id=element.element_id, replacement=replacement)
    return SuggestedFix(description=f"Change to {describe_reading(replacement)}", edits=(edit,))


def _confidence_of_alternative(alternative: AlternativeReading) -> float:
    return alternative.confidence

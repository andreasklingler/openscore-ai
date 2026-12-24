from dataclasses import replace
from fractions import Fraction

from app.api.review import (
    BoxResponse,
    SuggestedActionKind,
    review_issue_response_from_issue,
    review_state_response_from_review_state,
)
from app.domain.jobs.job import JobState
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.review.corrections.page_issues import transcription_failed_issue
from app.domain.review.model.edits import ReplaceEvent
from app.domain.review.model.issue_id import issue_id_for_element, issue_id_for_score
from app.domain.review.model.issues import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.provenance import RestReading
from app.domain.score.basics.score_position import ScorePosition
from app.domain.score.model.events import Note
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Score
from app.services.review.review_service import ReviewState
from tests.support.sample_scores import WHOLE, score_with_every_field, score_with_v2_fields
from tests.unit.domain.review.rule_checks.score_builders import full_measure, score_of

UNSURE_NOTE_ID = element_id_from_text("P1-pg1-m1-v1-e1")
CHANGE_TO_WHOLE_REST = SuggestedFix(
    description="Change to a whole rest",
    edits=(ReplaceEvent(element_id=UNSURE_NOTE_ID, replacement=RestReading(duration=WHOLE)),),
)


def unsure_note_issue() -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name="low_confidence", target_id=UNSURE_NOTE_ID, finding_key="confidence"
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name="low_confidence",
        level=IssueLevel.ELEMENT,
        target_id=UNSURE_NOTE_ID,
        page_number=1,
        position=ScorePosition(measure_index=0, offset=Fraction(0)),
        message="This note is hard to read.",
        suggested_action=CHANGE_TO_WHOLE_REST,
    )


def part_issue() -> ReviewIssue:
    part_id = element_id_from_text("P2")
    issue_id = issue_id_for_element(check_name="part_range", target_id=part_id, finding_key="r")
    return ReviewIssue(
        issue_id=issue_id,
        check_name="part_range",
        level=IssueLevel.PART,
        target_id=part_id,
        message="The part is out of range.",
    )


def test_element_issue_gets_the_box_of_its_target_and_the_fix_in_words() -> None:
    response = review_issue_response_from_issue(
        issue=unsure_note_issue(), score=score_with_every_field()
    )

    assert response.box == BoxResponse(x0=0.1, y0=0.2, x1=0.3, y1=0.4)
    assert response.suggested_action is SuggestedActionKind.FIX
    assert response.fix_description == "Change to a whole rest"


def test_element_issue_keeps_where_to_show_it() -> None:
    response = review_issue_response_from_issue(
        issue=unsure_note_issue(), score=score_with_every_field()
    )

    assert response.issue_id == "low_confidence:P1-pg1-m1-v1-e1:confidence"
    assert (response.level, response.target_id) == (IssueLevel.ELEMENT, UNSURE_NOTE_ID)
    assert (response.page_number, response.measure_index) == (1, 0)


def test_page_issue_offers_a_retry_and_has_no_box() -> None:
    response = review_issue_response_from_issue(
        issue=transcription_failed_issue(2), score=score_with_every_field()
    )

    assert response.suggested_action is SuggestedActionKind.RETRY_PAGE
    assert (response.box, response.fix_description, response.measure_index) == (None, None, None)


def test_issue_about_a_part_has_no_box() -> None:
    response = review_issue_response_from_issue(issue=part_issue(), score=score_with_every_field())

    assert response.box is None
    assert response.suggested_action is None


def test_review_state_response_lists_failed_pages_in_order() -> None:
    score_issue_id = issue_id_for_score(check_name="part_lengths", finding_key="measures")
    score_issue = ReviewIssue(
        issue_id=score_issue_id,
        check_name="part_lengths",
        level=IssueLevel.SCORE,
        message="The parts have different lengths.",
    )
    review_state = ReviewState(
        job_state=JobState.READY_FOR_REVIEW,
        score_version=ScoreVersion(3),
        score=score_with_every_field(),
        open_issues=(score_issue,),
        decided_count=0,
        missing_page_numbers=frozenset({4, 2}),
    )

    response = review_state_response_from_review_state(review_state)

    assert response.failed_page_numbers == [2, 4]
    assert response.score_version == 3
    assert [issue.issue_id for issue in response.open_issues] == [score_issue_id]


def test_review_state_response_carries_the_score_metadata() -> None:
    review_state = ReviewState(
        job_state=JobState.READY_FOR_REVIEW,
        score_version=ScoreVersion(1),
        score=score_with_v2_fields(),
        open_issues=(),
        decided_count=0,
        missing_page_numbers=frozenset(),
    )

    response = review_state_response_from_review_state(review_state)

    assert response.title == "Ave verum"
    assert response.composer is None
    assert response.date_text == "Ostern 1891"


def score_of_two_parts() -> Score:
    """One bar of quarter notes in each of two parts, the second part called P2."""
    one_part = score_of(full_measure(0))
    second_bar = score_of(full_measure(0), full_measure(1)).parts[0].measures[1]
    second_part = replace(
        one_part.parts[0],
        element_id=element_id_from_text("P2"),
        measures=(replace(second_bar, index=0),),
    )
    return replace(one_part, parts=(*one_part.parts, second_part))


def measure_issue_of(measure: Measure) -> ReviewIssue:
    issue_id = issue_id_for_element(
        check_name="measure_duration", target_id=measure.element_id, finding_key="1"
    )
    return ReviewIssue(
        issue_id=issue_id,
        check_name="measure_duration",
        level=IssueLevel.MEASURE,
        target_id=measure.element_id,
        page_number=1,
        position=ScorePosition(measure_index=0, offset=Fraction(0)),
        message="The bar is too short.",
    )


def note_ids_of(measure: Measure) -> list[str]:
    return [event.element_id for event in measure.voices[0].events if isinstance(event, Note)]


def test_measure_issue_in_a_score_with_one_part_lists_nothing_to_highlight() -> None:
    score = score_of(full_measure(0))

    response = review_issue_response_from_issue(
        issue=measure_issue_of(score.parts[0].measures[0]), score=score
    )

    assert response.highlight_element_ids is None


def test_measure_issue_of_a_later_part_lists_that_bars_notes() -> None:
    score = score_of_two_parts()
    second_part_bar = score.parts[1].measures[0]

    response = review_issue_response_from_issue(
        issue=measure_issue_of(second_part_bar), score=score
    )

    assert response.highlight_element_ids == note_ids_of(second_part_bar)


def test_issue_of_a_score_with_two_parts_names_its_part() -> None:
    score = score_of_two_parts()

    response = review_issue_response_from_issue(
        issue=measure_issue_of(score.parts[1].measures[0]), score=score
    )

    assert response.part_label == score.parts[1].name


def test_measure_issue_of_an_empty_bar_of_a_later_part_names_that_parts_staff() -> None:
    two_parts = score_of_two_parts()
    bar = two_parts.parts[1].measures[0]
    empty_bar = replace(bar, voices=(replace(bar.voices[0], events=()),))
    empty_part = replace(two_parts.parts[1], measures=(empty_bar,))
    score = replace(two_parts, parts=(two_parts.parts[0], empty_part))

    response = review_issue_response_from_issue(issue=measure_issue_of(empty_bar), score=score)

    assert response.empty_bar_staff_indexes == [1]


def test_measure_issue_of_a_bar_with_notes_names_no_staff() -> None:
    score = score_of_two_parts()

    response = review_issue_response_from_issue(
        issue=measure_issue_of(score.parts[1].measures[0]), score=score
    )

    assert response.empty_bar_staff_indexes is None

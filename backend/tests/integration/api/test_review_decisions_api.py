"""The decision and finish routes: accept or keep one issue, and finish the review."""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.api.jobs import (
    JobResponse,
)
from app.api.review import (
    ReviewStateResponse,
)
from app.core.config import (
    AppSettings,
)
from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.job import (
    Job,
    JobState,
)
from app.domain.review.corrections.pre_correction import (
    pre_correct_bars,
)
from app.domain.review.model.issues import (
    ReviewIssue,
)
from app.domain.review.rule_checks.layer.rule_check_layer import (
    RuleCheckLayer,
)
from app.domain.score.basics.duration import (
    NoteValue,
)
from app.domain.score.model.events import (
    Note,
)
from app.domain.score.model.score import (
    Score,
)
from app.domain.shared.errors import (
    ErrorCode,
)
from app.imaging.pixels.page_analysis import (
    AnalyzedPage,
)
from app.imaging.pixels.page_pixels import (
    UnreadablePageImageError,
)
from app.main import (
    create_app,
)
from app.services.review.page_analysis_cache import (
    PageAnalysisCache,
)
from app.storage.repositories.score_version_repository import (
    ScoreVersionRepository,
)
from tests.integration.api.stored_jobs import StoredJobs, read_error_code
from tests.support.sample_scores import (
    score_with_a_short_middle_measure,
    score_with_a_tie_into_a_rest,
    smallest_score,
)

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"
TIE_ISSUE_ID = "tie_target:P1-pg1-m1-v1-e1:tie"
# A low-confidence rest without alternative readings: the issue suggests no fix.
REST_ISSUE_ID = "low_confidence:P1-pg1-m1-v1-e1:confidence"
FAILED_PAGE_ISSUE_ID = "transcription_failed:page 2:2"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def keep_the_rest_issue(*, client: TestClient, job: Job) -> None:
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}
    client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)


def open_issue_ids(review_state: ReviewStateResponse) -> list[str]:
    return [issue.issue_id for issue in review_state.open_issues]


def test_accepting_a_fix_saves_the_next_version_and_hides_the_issue(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    decision = {"issue_id": TIE_ISSUE_ID, "kind": "accept", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.OK
    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.score_version == 2
    assert review_state.decided_count == 1
    assert TIE_ISSUE_ID not in open_issue_ids(review_state)


def test_accepted_fix_is_saved_in_the_new_score_version(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    decision = {"issue_id": TIE_ISSUE_ID, "kind": "accept", "score_version": 1}

    client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    with stored_jobs.session_factory() as session:
        saved_version = ScoreVersionRepository(session=session).get_current_version(job.id)
    first_event = saved_version.score.parts[0].measures[0].voices[0].events[0]
    assert isinstance(first_event, Note)
    assert not first_event.tied_to_next


def test_keeping_an_issue_hides_it_without_a_new_version(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.score_version == 1
    assert review_state.decided_count == 1
    assert REST_ISSUE_ID not in open_issue_ids(review_state)


def test_kept_issue_stays_hidden_in_the_review_state(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    keep_the_rest_issue(client=client, job=job)

    response = client.get(f"{JOBS_URL}/{job.id}/review")

    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert REST_ISSUE_ID not in open_issue_ids(review_state)
    assert review_state.decided_count == 1


def test_keeping_an_issue_answers_the_same_state_as_checking_again(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    decision = {"issue_id": TIE_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    checked_again = client.get(f"{JOBS_URL}/{job.id}/review")
    assert response.json() == checked_again.json()


def test_decision_on_an_old_score_version_answers_score_version_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.save_next_version(job=job, score=smallest_score())
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.SCORE_VERSION_CONFLICT


def test_deciding_an_issue_twice_answers_issue_not_open(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    keep_the_rest_issue(client=client, job=job)
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.ISSUE_NOT_OPEN


def test_decision_on_an_unknown_issue_answers_issue_not_open(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    decision = {"issue_id": "tie_target:P1-pg1-m1-v1-e9:tie", "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.ISSUE_NOT_OPEN


def test_accepting_an_issue_without_a_fix_answers_no_suggested_fix(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    decision = {"issue_id": REST_ISSUE_ID, "kind": "accept", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.NO_SUGGESTED_FIX


def test_decision_on_a_page_issue_answers_use_page_retry(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    decision = {"issue_id": FAILED_PAGE_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.USE_PAGE_RETRY


def test_decision_while_a_page_is_retried_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.set_job_state(job=job, state=JobState.RETRYING_PAGE)
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_decision_with_an_unknown_kind_is_an_invalid_request(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    decision = {"issue_id": REST_ISSUE_ID, "kind": "ignore", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) is ErrorCode.INVALID_REQUEST


def test_decision_for_an_unknown_job_answers_not_found(client: TestClient) -> None:
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{UNKNOWN_JOB_ID}/decisions", json=decision)

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_finishing_the_review_marks_the_job_reviewed(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())

    response = client.post(f"{JOBS_URL}/{job.id}/review/finish")

    assert response.status_code == HTTPStatus.OK
    job_response = JobResponse.model_validate_json(response.content)
    assert job_response.state is JobState.REVIEWED
    assert len(job_response.pages) == 2


def test_finishing_a_finished_review_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    client.post(f"{JOBS_URL}/{job.id}/review/finish")

    response = client.post(f"{JOBS_URL}/{job.id}/review/finish")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_finishing_while_a_page_is_retried_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.set_job_state(job=job, state=JobState.RETRYING_PAGE)

    response = client.post(f"{JOBS_URL}/{job.id}/review/finish")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_decision_after_finishing_answers_job_state_conflict(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    client.post(f"{JOBS_URL}/{job.id}/review/finish")
    decision = {"issue_id": REST_ISSUE_ID, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT


def test_finishing_the_review_of_an_unknown_job_answers_not_found(client: TestClient) -> None:
    response = client.post(f"{JOBS_URL}/{UNKNOWN_JOB_ID}/review/finish")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_accepting_another_offered_fix_applies_that_one(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_short_middle_measure())
    review_url = f"{JOBS_URL}/{job.id}/review"
    review_state = ReviewStateResponse.model_validate_json(client.get(review_url).content)
    (issue,) = [
        issue for issue in review_state.open_issues if issue.check_name == "measure_duration"
    ]
    decision = {"issue_id": issue.issue_id, "kind": "accept", "score_version": 1, "fix_index": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.OK
    assert issue.fix_description == "Make the C4 quarter at position 1 a half"
    assert issue.other_fix_descriptions is not None
    assert issue.other_fix_descriptions[0] == "Make the C4 quarter at position 2 a half"
    with stored_jobs.session_factory() as session:
        saved_version = ScoreVersionRepository(session=session).get_current_version(job.id)
    second_note = saved_version.score.parts[0].measures[1].voices[0].events[1]
    assert isinstance(second_note, Note)
    assert second_note.duration.note_value == NoteValue.HALF


def test_accepting_a_fix_the_issue_does_not_offer_is_refused(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    decision = {"issue_id": TIE_ISSUE_ID, "kind": "accept", "score_version": 1, "fix_index": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert read_error_code(response.content) == ErrorCode.NO_SUGGESTED_FIX


def test_keeping_a_corrected_bar_leaves_no_further_issue_for_it(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = pre_correct_bars(score_with_a_short_middle_measure()).score
    job = stored_jobs.create_job_ready_for_review(score=score)
    review_url = f"{JOBS_URL}/{job.id}/review"
    review_state = ReviewStateResponse.model_validate_json(client.get(review_url).content)
    (issue,) = [
        issue for issue in review_state.open_issues if issue.check_name == "measure_duration"
    ]
    decision = {"issue_id": issue.issue_id, "kind": "keep", "score_version": 1}

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    assert issue.is_pre_corrected
    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.score_version == 1
    assert issue.issue_id not in open_issue_ids(review_state)


def test_restoring_what_was_read_is_not_corrected_or_flagged_again(
    client: TestClient, stored_jobs: StoredJobs
) -> None:
    score = pre_correct_bars(score_with_a_short_middle_measure()).score
    job = stored_jobs.create_job_ready_for_review(score=score)
    review_url = f"{JOBS_URL}/{job.id}/review"
    review_state = ReviewStateResponse.model_validate_json(client.get(review_url).content)
    (issue,) = [
        issue for issue in review_state.open_issues if issue.check_name == "measure_duration"
    ]
    assert issue.other_fix_descriptions is not None
    decision = {
        "issue_id": issue.issue_id,
        "kind": "accept",
        "score_version": 1,
        "fix_index": len(issue.other_fix_descriptions),
    }

    response = client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)

    review_state = ReviewStateResponse.model_validate_json(response.content)
    assert review_state.score_version == 2
    assert issue.issue_id not in open_issue_ids(review_state)
    with stored_jobs.session_factory() as session:
        saved_version = ScoreVersionRepository(session=session).get_current_version(job.id)
    assert saved_version.score == score_with_a_short_middle_measure()


def test_keeping_and_reading_the_review_again_check_the_score_only_once(
    app_settings: AppSettings, stored_jobs: StoredJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The stored pages are no real images, and a check that cannot read one is not kept.
    settings = app_settings.model_copy(update={"review_note_head_check_enabled": False})
    client = TestClient(create_app(settings=settings))
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    checked_scores: list[Score] = []
    run_rule_checks = RuleCheckLayer.run

    async def counted_run(layer: RuleCheckLayer, score: Score) -> tuple[ReviewIssue, ...]:
        checked_scores.append(score)
        return await run_rule_checks(layer, score)

    monkeypatch.setattr(RuleCheckLayer, "run", counted_run)
    decision = {"issue_id": TIE_ISSUE_ID, "kind": "keep", "score_version": 1}

    client.get(f"{JOBS_URL}/{job.id}/review")
    client.post(f"{JOBS_URL}/{job.id}/decisions", json=decision)
    client.get(f"{JOBS_URL}/{job.id}/review")

    assert len(checked_scores) == 1


def test_a_check_that_could_not_read_a_page_is_not_kept(
    client: TestClient, stored_jobs: StoredJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    read_hashes: list[ContentHash] = []

    def unreadable_page(_cache: PageAnalysisCache, image_hash: ContentHash) -> AnalyzedPage:
        read_hashes.append(image_hash)
        message = "unreadable"
        raise UnreadablePageImageError(message)

    monkeypatch.setattr(PageAnalysisCache, "analyzed_page", unreadable_page)

    client.get(f"{JOBS_URL}/{job.id}/review")
    client.get(f"{JOBS_URL}/{job.id}/review")

    assert len(read_hashes) == 2

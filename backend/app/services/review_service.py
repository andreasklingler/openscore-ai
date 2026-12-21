"""Review use cases of the API: the review state of a job, its page images and its score.

Issues are never stored. Every review state runs the rule checks again on the current score
version (they are pure and fast) and adds one page issue per page missing from the score.
"""

from dataclasses import dataclass

import anyio.to_thread
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.content_hash import ContentHash
from app.domain.jobs import (
    Job,
    JobId,
    JobState,
    JobStateConflictError,
    page_numbers_missing_from_score,
)
from app.domain.review.issue_id import IssueId
from app.domain.review.issue_order import open_issues_in_review_order
from app.domain.review.issues import ReviewIssue
from app.domain.review.page_issues import transcription_failed_issues
from app.domain.review.rule_checks.rule_check_layer import RuleCheckLayer
from app.domain.review.rule_checks.settings import RuleCheckSettings
from app.domain.score.score import Score
from app.domain.score_versions import SavedScoreVersion, ScoreVersion
from app.exporters.music21_export import musicxml_from_score
from app.storage.file_store import FileStore
from app.storage.job_repository import JobRepository
from app.storage.page_repository import PageKey, PageRepository
from app.storage.score_version_repository import ScoreVersionRepository

REVIEWABLE_JOB_STATES = frozenset({JobState.READY_FOR_REVIEW, JobState.RETRYING_PAGE})
"""States in which the review screen can show a job."""

JOB_STATES_WITH_A_SCORE = frozenset(
    {JobState.READY_FOR_REVIEW, JobState.RETRYING_PAGE, JobState.REVIEWED}
)
"""States in which a job has a score to render, from `ready_for_review` on."""

JOB_STATES_WITH_PAGE_IMAGES = frozenset(JobState) - {JobState.UPLOADED, JobState.PREPARING}
"""States after `preparing`, in which a job has its page images. A failed job keeps them."""

NO_DECIDED_ISSUES: frozenset[IssueId] = frozenset()
"""Decisions are not stored yet (they come with review decisions, WP20), so none are hidden."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewState:
    """What the review screen shows for a job.

    Attributes:
        job_state: The job's state: `ready_for_review` or `retrying_page`.
        score_version: The current score version, which the issues were found on.
        score: The score of that version, to describe the issues' targets.
        open_issues: The issues without a decision, in review order.
        decided_count: How many issues the user has decided on.
        missing_page_numbers: Pages missing from the score, because they failed or are being
            read again.
    """

    job_state: JobState
    score_version: ScoreVersion
    score: Score
    open_issues: tuple[ReviewIssue, ...]
    decided_count: int
    missing_page_numbers: frozenset[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class _StoredReviewInput:
    """What a review state is built from, as loaded from the database."""

    job: Job
    current_version: SavedScoreVersion
    missing_page_numbers: frozenset[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreVersionKey:
    """Names one score version of one job.

    Attributes:
        job_id: The job the score belongs to.
        version: The score version.
    """

    job_id: JobId
    version: ScoreVersion


def rule_check_settings_from_app_settings(settings: AppSettings) -> RuleCheckSettings:
    """Take the rule check thresholds from the app config."""
    return RuleCheckSettings(
        low_confidence_threshold=settings.review_low_confidence_threshold,
        max_ledger_lines=settings.review_max_ledger_lines,
    )


class ReviewService:
    """Builds review states and loads the files the review screen shows."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        file_store: FileStore,
        rule_check_settings: RuleCheckSettings,
    ) -> None:
        """Use `session_factory` for the database, `file_store` for page images, and thresholds."""
        self._session_factory = session_factory
        self._file_store = file_store
        self._rule_check_settings = rule_check_settings

    async def get_review_state(self, job_id: JobId) -> ReviewState:
        """Check the current score version and return its open issues in review order.

        The database is read in a worker thread, because it blocks; the checks run on the
        event loop, because later review layers wait on the network.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review` or `retrying_page`.
        """
        stored_input = await anyio.to_thread.run_sync(self._load_review_input, job_id)
        rule_check_layer = RuleCheckLayer(
            settings=self._rule_check_settings,
            failed_page_numbers=stored_input.missing_page_numbers,
        )
        score = stored_input.current_version.score
        rule_check_issues = await rule_check_layer.run(score)
        page_issues = transcription_failed_issues(stored_input.missing_page_numbers)
        open_issues = open_issues_in_review_order(
            issues=(*page_issues, *rule_check_issues), decided_issue_ids=NO_DECIDED_ISSUES
        )
        return ReviewState(
            job_state=stored_input.job.state,
            score_version=stored_input.current_version.version,
            score=score,
            open_issues=open_issues,
            decided_count=len(NO_DECIDED_ISSUES),
            missing_page_numbers=stored_input.missing_page_numbers,
        )

    def load_page_image(self, *, job_id: JobId, page_number: int) -> bytes:
        """Return the PNG of one page of a job, in any state after `preparing`.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job's pages are not prepared yet.
            JobPageNotFoundError: If the job has no page with that number.
        """
        page = PageKey(job_id=job_id, page_number=page_number)
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            _require_job_state_in(job=job, allowed_states=JOB_STATES_WITH_PAGE_IMAGES)
            job_page = PageRepository(session=session).get_page(page)
        image_hash = ContentHash(sha256_hex=job_page.image_sha256)
        return self._file_store.load_page_image(image_hash=image_hash)

    def musicxml_of_score_version(self, score_version_key: ScoreVersionKey) -> bytes:
        """Return one score version of a job as MusicXML, from `ready_for_review` on.

        Raises:
            JobNotFoundError: If there is no job with the key's job id.
            JobStateConflictError: If the job has no score yet, or failed.
            ScoreVersionNotFoundError: If the job has no such score version.
            UnsupportedScoreForExportError: If the score uses something MusicXML export can't
                write yet.
        """
        job_id = score_version_key.job_id
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            _require_job_state_in(job=job, allowed_states=JOB_STATES_WITH_A_SCORE)
            saved_version = ScoreVersionRepository(session=session).get_version(
                job_id=job_id, version=score_version_key.version
            )
        return musicxml_from_score(saved_version.score)

    def _load_review_input(self, job_id: JobId) -> _StoredReviewInput:
        """Load the job, its current score version and its missing pages in one session."""
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            _require_job_state_in(job=job, allowed_states=REVIEWABLE_JOB_STATES)
            current_version = ScoreVersionRepository(session=session).get_current_version(job_id)
            pages = PageRepository(session=session).list_pages(job_id)
        missing_page_numbers = page_numbers_missing_from_score(pages)
        return _StoredReviewInput(
            job=job, current_version=current_version, missing_page_numbers=missing_page_numbers
        )


def _require_job_state_in(*, job: Job, allowed_states: frozenset[JobState]) -> None:
    """Raise `JobStateConflictError` unless the job is in one of `allowed_states`."""
    if job.state not in allowed_states:
        message = f"This is not possible while the job is {job.state}."
        raise JobStateConflictError(message=message)

"""Review use cases of the API: review state, decisions, page retry, finishing, files.

Issues are never stored. Every review state runs the rule checks again on the current score
version (they are pure and fast), adds one page issue per page missing from the score and
hides the issues that have a decision. Only score versions and decisions are stored.
"""

from dataclasses import dataclass
from typing import assert_never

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
from app.domain.review.apply_fix import StaleEditError, apply_suggested_fix
from app.domain.review.deciding import (
    open_issue_with_id,
    require_not_a_page_issue,
    suggested_fix_to_accept,
)
from app.domain.review.decisions import DecisionKind, ReviewDecision
from app.domain.review.issue_order import open_issues_in_review_order
from app.domain.review.issues import ReviewIssue
from app.domain.review.page_issues import transcription_failed_issues
from app.domain.review.recorded_decisions import RecordedDecision, decided_issue_ids
from app.domain.review.rule_checks.rule_check_layer import RuleCheckLayer
from app.domain.review.rule_checks.settings import RuleCheckSettings
from app.domain.score.score import Score
from app.domain.score_versions import (
    SavedScoreVersion,
    ScoreVersion,
    ScoreVersionConflictError,
    next_score_version,
)
from app.exporters.music21_export import musicxml_from_score
from app.services.job_service import JobWithPages
from app.storage.file_store import FileStore
from app.storage.job_repository import JobRepository
from app.storage.page_repository import PageKey, PageRepository
from app.storage.review_decision_repository import ReviewDecisionRepository
from app.storage.score_version_repository import ScoreVersionRepository

REVIEWABLE_JOB_STATES = frozenset({JobState.READY_FOR_REVIEW, JobState.RETRYING_PAGE})
"""States in which the review screen can show a job."""

JOB_STATES_WITH_A_SCORE = frozenset(
    {JobState.READY_FOR_REVIEW, JobState.RETRYING_PAGE, JobState.REVIEWED}
)
"""States in which a job has a score to render, from `ready_for_review` on."""

JOB_STATES_WITH_PAGE_IMAGES = frozenset(JobState) - {JobState.UPLOADED, JobState.PREPARING}
"""States after `preparing`, in which a job has its page images. A failed job keeps them."""

DECIDABLE_JOB_STATES = frozenset({JobState.READY_FOR_REVIEW})
"""States in which the user can decide on issues and finish the review: not during a retry."""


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
class IssueDecision:
    """A decision the user sent from the review screen.

    Attributes:
        job_id: The job under review.
        decision: The issue decided on, and whether to accept its fix or keep the score.
        seen_score_version: The score version the user was looking at.
    """

    job_id: JobId
    decision: ReviewDecision
    seen_score_version: ScoreVersion


@dataclass(frozen=True, slots=True, kw_only=True)
class _StoredReviewInput:
    """What a review state is built from, as loaded from the database."""

    job: Job
    current_version: SavedScoreVersion
    missing_page_numbers: frozenset[int]
    decisions: tuple[RecordedDecision, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _DecisionToSave:
    """A decision ready to be saved, with the score version it produces if it is an accept.

    Attributes:
        decision: The decision as it is stored.
        fixed_score: The score with the accepted fix applied; `None` for keep.
    """

    decision: RecordedDecision
    fixed_score: Score | None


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
        open_issues = await self._find_open_issues(stored_input)
        return ReviewState(
            job_state=stored_input.job.state,
            score_version=stored_input.current_version.version,
            score=stored_input.current_version.score,
            open_issues=open_issues,
            decided_count=len(stored_input.decisions),
            missing_page_numbers=stored_input.missing_page_numbers,
        )

    async def decide_issue(self, issue_decision: IssueDecision) -> ReviewState:
        """Accept or keep one open issue, then return the new review state.

        The issue is looked up by running the checks again on the version the user saw, so an
        accept applies the server's own suggested fix. An accept saves the fixed score as the
        next version together with the decision, in one transaction; a keep saves only the
        decision.

        Raises:
            JobNotFoundError: If there is no job with the decision's job id.
            JobStateConflictError: If the job is not `ready_for_review`.
            ScoreVersionConflictError: If the seen version is not the current one, or another
                save won the race.
            IssueNotOpenError: If the issue is unknown or already decided.
            UsePageRetryError: If the issue is a page issue.
            NoSuggestedFixError: If an accept was sent for an issue without a suggested fix.
        """
        job_id = issue_decision.job_id
        stored_input = await anyio.to_thread.run_sync(self._load_review_input, job_id)
        _require_job_state_in(job=stored_input.job, allowed_states=DECIDABLE_JOB_STATES)
        _require_seen_version_is_current(
            seen_score_version=issue_decision.seen_score_version,
            current_version=stored_input.current_version.version,
        )
        open_issues = await self._find_open_issues(stored_input)
        issue = open_issue_with_id(
            open_issues=open_issues, issue_id=issue_decision.decision.issue_id
        )
        require_not_a_page_issue(issue)
        decision_to_save = _build_decision_to_save(
            issue_decision=issue_decision, issue=issue, score=stored_input.current_version.score
        )
        await anyio.to_thread.run_sync(self._save_decision, decision_to_save)
        return await self.get_review_state(job_id)

    def finish_review(self, job_id: JobId) -> JobWithPages:
        """Mark the job `reviewed`; open issues stay as transcribed, like a keep.

        Decisions are final and a finished review cannot be reopened. The job is exported from
        its last score version.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
        """
        with self._session_factory() as session:
            job = JobRepository(session=session).move_job_from_state(
                job_id=job_id, from_state=JobState.READY_FOR_REVIEW, to_state=JobState.REVIEWED
            )
            pages = PageRepository(session=session).list_pages(job_id)
            session.commit()
        return JobWithPages(job=job, pages=tuple(pages))

    def queue_page_retry(self, *, job_id: JobId, page_number: int) -> JobWithPages:
        """Queue a failed page to be read again; the job is `retrying_page` until it is done.

        One transaction moves the job from `ready_for_review` to `retrying_page` and the page
        from `failed` to `retry_queued`, so either both change or neither. The worker picks the
        retry up within seconds. Also allowed after the sheet budget ran out: a retry has its
        own token limit.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review`.
            JobPageNotFoundError: If the job has no page with that number.
            PageNotFailedError: If the page is not `failed`.
        """
        page = PageKey(job_id=job_id, page_number=page_number)
        with self._session_factory() as session:
            job = JobRepository(session=session).move_job_from_state(
                job_id=job_id,
                from_state=JobState.READY_FOR_REVIEW,
                to_state=JobState.RETRYING_PAGE,
            )
            page_repository = PageRepository(session=session)
            page_repository.queue_page_retry(page)
            pages = page_repository.list_pages(job_id)
            session.commit()
        return JobWithPages(job=job, pages=tuple(pages))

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

    async def _find_open_issues(self, stored_input: _StoredReviewInput) -> tuple[ReviewIssue, ...]:
        """Run the checks, add the page issues, hide decided issues and sort them."""
        rule_check_layer = RuleCheckLayer(
            settings=self._rule_check_settings,
            failed_page_numbers=stored_input.missing_page_numbers,
        )
        rule_check_issues = await rule_check_layer.run(stored_input.current_version.score)
        page_issues = transcription_failed_issues(stored_input.missing_page_numbers)
        return open_issues_in_review_order(
            issues=(*page_issues, *rule_check_issues),
            decided_issue_ids=decided_issue_ids(stored_input.decisions),
        )

    def _load_review_input(self, job_id: JobId) -> _StoredReviewInput:
        """Load the job, its current score version, missing pages and decisions in one session."""
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            _require_job_state_in(job=job, allowed_states=REVIEWABLE_JOB_STATES)
            current_version = ScoreVersionRepository(session=session).get_current_version(job_id)
            pages = PageRepository(session=session).list_pages(job_id)
            decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
        missing_page_numbers = page_numbers_missing_from_score(pages)
        return _StoredReviewInput(
            job=job,
            current_version=current_version,
            missing_page_numbers=missing_page_numbers,
            decisions=decisions,
        )

    def _save_decision(self, decision_to_save: _DecisionToSave) -> None:
        """Save the decision, and the fixed score for an accept, in one transaction.

        The job is first moved from `ready_for_review` to itself: that checks the state again
        and takes the write lock, so a page retry or finishing the review that starts at the
        same time cannot slip in before the decision is committed.
        """
        decision = decision_to_save.decision
        job_id = decision.job_id
        with self._session_factory() as session:
            JobRepository(session=session).move_job_from_state(
                job_id=job_id,
                from_state=JobState.READY_FOR_REVIEW,
                to_state=JobState.READY_FOR_REVIEW,
            )
            score_version_repository = ScoreVersionRepository(session=session)
            if decision_to_save.fixed_score is None:
                _require_seen_version_is_current(
                    seen_score_version=decision.seen_score_version,
                    current_version=score_version_repository.get_current_version_number(job_id),
                )
            else:
                score_version_repository.save_next_version(
                    job_id=job_id,
                    score=decision_to_save.fixed_score,
                    based_on_version=decision.seen_score_version,
                )
            ReviewDecisionRepository(session=session).save_decision(decision)
            session.commit()


def _build_decision_to_save(
    *, issue_decision: IssueDecision, issue: ReviewIssue, score: Score
) -> _DecisionToSave:
    """Build the stored decision; for an accept, apply the issue's fix to a new score.

    Raises:
        NoSuggestedFixError: If an accept was sent for an issue without a suggested fix.
        ScoreVersionConflictError: If the fix no longer fits the score.
    """
    match issue_decision.decision.kind:
        case DecisionKind.ACCEPT:
            return _accept_to_save(issue_decision=issue_decision, issue=issue, score=score)
        case DecisionKind.KEEP:
            keep = RecordedDecision(
                job_id=issue_decision.job_id,
                issue_id=issue.issue_id,
                kind=DecisionKind.KEEP,
                seen_score_version=issue_decision.seen_score_version,
                produced_score_version=None,
                accepted_edits=(),
            )
            return _DecisionToSave(decision=keep, fixed_score=None)
        case _:
            assert_never(issue_decision.decision.kind)


def _accept_to_save(
    *, issue_decision: IssueDecision, issue: ReviewIssue, score: Score
) -> _DecisionToSave:
    """Apply the issue's suggested fix and record exactly the edits that were applied."""
    fix = suggested_fix_to_accept(issue)
    try:
        fixed_score = apply_suggested_fix(score=score, fix=fix)
    except StaleEditError as error:
        message = "The suggested fix no longer fits the score; reload the review."
        raise ScoreVersionConflictError(message=message) from error
    seen_score_version = issue_decision.seen_score_version
    accept = RecordedDecision(
        job_id=issue_decision.job_id,
        issue_id=issue.issue_id,
        kind=DecisionKind.ACCEPT,
        seen_score_version=seen_score_version,
        produced_score_version=next_score_version(seen_score_version),
        accepted_edits=fix.edits,
    )
    return _DecisionToSave(decision=accept, fixed_score=fixed_score)


def _require_seen_version_is_current(
    *, seen_score_version: ScoreVersion, current_version: ScoreVersion | None
) -> None:
    """Raise `ScoreVersionConflictError` unless the user decided on the current version."""
    if seen_score_version != current_version:
        message = (
            f"You looked at score version {seen_score_version}, but the current one is "
            f"{current_version}; reload the review."
        )
        raise ScoreVersionConflictError(message=message)


def _require_job_state_in(*, job: Job, allowed_states: frozenset[JobState]) -> None:
    """Raise `JobStateConflictError` unless the job is in one of `allowed_states`."""
    if job.state not in allowed_states:
        message = f"This is not possible while the job is {job.state}."
        raise JobStateConflictError(message=message)

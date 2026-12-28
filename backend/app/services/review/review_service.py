"""Review use cases of the API: review state, decisions, page retry, finishing, files.

Issues are never stored. A review state runs the checks on the current score version, adds one
page issue per page missing from the score and hides the issues that have a decision. The check
of each job is kept in memory until something it reads changes, see `review_check_cache.py`.
Only score versions and decisions are stored.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import assert_never

import anyio.to_thread
from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.content_hash import ContentHash, content_hash_of_bytes
from app.domain.jobs.job import (
    Job,
    JobId,
    JobPage,
    JobState,
    page_numbers_missing_from_score,
    require_job_state_in,
)
from app.domain.jobs.part_sheet import PartSheetKey
from app.domain.jobs.score_versions import (
    FIRST_SCORE_VERSION,
    SavedScoreVersion,
    ScoreVersion,
    ScoreVersionConflictError,
    next_score_version,
)
from app.domain.part_sheets.reviewing.issue_builder import ConfirmedPartSheet
from app.domain.part_sheets.reviewing.review_layer import differences_to_judge
from app.domain.parts.model.part_assignment import PartAssignment, StaffPosition, SurveyNotice
from app.domain.review.ai_solving.resolutions import Resolution
from app.domain.review.corrections.automatic_corrections import apply_automatic_corrections
from app.domain.review.corrections.case_limit import CaseLimit, issues_within_case_limit
from app.domain.review.corrections.confirmed_doubts import without_confirmed_doubts
from app.domain.review.corrections.pre_correction import unconfirmed_corrected_element_ids
from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.handling.deciding import (
    open_issue_with_id,
    require_not_a_page_issue,
    suggested_fix_to_accept,
)
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.decisions import DecisionKind, ReviewDecision
from app.domain.review.model.issues import ReviewIssue
from app.domain.review.model.recorded_decisions import RecordedDecision, decided_issue_ids
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.score import Score
from app.domain.sheet.layout import PageLayout
from app.services.checking.check_settings import ReviewCheckSettings
from app.services.checking.review_check_cache import CheckInputs, CheckResult, ReviewCheckCache
from app.services.checking.score_checks import ScoreChecker
from app.services.common.confirmed_part_sheets import load_confirmed_part_sheets
from app.services.common.musicxml_cache import MusicXmlCache, MusicXmlInputs, accepted_decisions_of
from app.services.jobs.job_service import JobWithPages
from app.storage.engine.file_store import FileStore
from app.storage.repositories.ai_resolution_repository import AiResolutionRepository
from app.storage.repositories.ai_usage_repository import AiUsageRepository
from app.storage.repositories.job_repository import JobRepository
from app.storage.repositories.page_repository import PageKey, PageRepository, page_key_of
from app.storage.repositories.part_sheet_repository import PartSheetRepository
from app.storage.repositories.review_decision_repository import ReviewDecisionRepository
from app.storage.repositories.score_version_repository import ScoreVersionRepository

REVISION_LENGTH = 16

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
        corrected_element_ids: Notes and rests corrected automatically and not decided on,
            which the screen marks.
        is_checking_part_sheets: Whether the AI still checks a part sheet against the score.
        ai_revision: Changes when the AI's answers do, which can change the score drawn for
            the same score version.
    """

    job_state: JobState
    score_version: ScoreVersion
    score: Score
    open_issues: tuple[ReviewIssue, ...]
    decided_count: int
    missing_page_numbers: frozenset[int]
    corrected_element_ids: frozenset[ElementId] = frozenset()
    is_checking_part_sheets: bool = False
    ai_revision: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class PartSheetDoubts:
    """What one part sheet says differently, for the AI to judge.

    Attributes:
        score: The corrected score the differences were found on.
        open_issues: The differences in notes and rests without a decision, one each.
        page_image_hashes: The image of each page that is in the score.
        sheet: The part sheet.
    """

    score: Score
    open_issues: tuple[ReviewIssue, ...]
    page_image_hashes: Mapping[int, ContentHash]
    sheet: ConfirmedPartSheet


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
    page_image_hashes: Mapping[int, ContentHash]
    """The image of each page that is in the score."""
    guessed_positions: frozenset[StaffPosition]
    """The staves whose part is only a guess."""
    survey_notice: SurveyNotice | None
    """Why the sheet survey does not name the parts, if it was meant to."""
    page_layouts: Mapping[int, PageLayout]
    """What image analysis found on each page that has a stored layout."""
    part_sheets: tuple[ConfirmedPartSheet, ...]
    """The read part sheets the user matched to a part."""
    resolutions: tuple[Resolution, ...] = ()
    """What the AI settled when the sheet was read and part sheets were matched."""
    is_checking_part_sheets: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class UnsavedReading:
    """A first reading before it is saved as version 1."""

    job_id: JobId
    score: Score
    part_assignment: PartAssignment


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckedReading:
    """What the checks say about an unsaved reading."""

    score: Score
    """The reading with the automatic corrections."""
    open_issues: tuple[ReviewIssue, ...]
    page_image_hashes: Mapping[int, ContentHash]


@dataclass(frozen=True, slots=True, kw_only=True)
class _CheckedVersion:
    """A job's score version and part assignment, as far as the checks need them."""

    job: Job
    version: SavedScoreVersion
    part_assignment: PartAssignment | None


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


def _revision_of(resolutions: tuple[Resolution, ...]) -> str:
    """A short fingerprint of the AI's answers."""
    return content_hash_of_bytes(repr(resolutions).encode()).sha256_hex[:REVISION_LENGTH]


class ReviewService:
    """Builds review states and loads the files the review screen shows."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        file_store: FileStore,
        check_settings: ReviewCheckSettings,
    ) -> None:
        """Use `session_factory` for the database, `file_store` for page images, and thresholds."""
        self._session_factory = session_factory
        self._file_store = file_store
        self._check_settings = check_settings
        self._score_checker = ScoreChecker(file_store=file_store, check_settings=check_settings)
        self._check_cache = ReviewCheckCache()
        self.musicxml_cache = MusicXmlCache()
        """The files shown on the review screen; the download shares them."""

    async def get_review_state(self, job_id: JobId) -> ReviewState:
        """Check the current score version and return its open issues in review order.

        The database is read in a worker thread, because it blocks; the checks run on the
        event loop, because later review layers wait on the network.

        Raises:
            JobNotFoundError: If there is no job with `job_id`.
            JobStateConflictError: If the job is not `ready_for_review` or `retrying_page`.
        """
        stored_input = await anyio.to_thread.run_sync(self._load_review_input, job_id)
        check = await self._kept_or_new_check(stored_input)
        return self._review_state(
            stored_input=stored_input,
            check=check,
            open_issues=_undecided_issues(check=check, stored_input=stored_input),
        )

    async def find_issues_before_review(self, reading: UnsavedReading) -> CheckedReading:
        """Check a score that is not saved yet, so it can be solved before the user sees it.

        Raises:
            JobNotFoundError: If there is no job with the reading's job id.
        """
        stored_input = await anyio.to_thread.run_sync(self._load_unsaved_input, reading)
        check = await self._score_checker.check(_check_inputs(stored_input))
        return CheckedReading(
            score=check.corrections.score,
            open_issues=_undecided_issues(check=check, stored_input=stored_input),
            page_image_hashes=stored_input.page_image_hashes,
        )

    def part_sheet_doubts(self, *, session: Session, key: PartSheetKey) -> PartSheetDoubts | None:
        """What a matched sheet says differently from the score; None if it is not matched.

        Reads through the caller's session, so it can be asked again under its write lock.

        Raises:
            JobNotFoundError: If there is no job with the key's job id.
            JobStateConflictError: If the job is not under review.
        """
        stored_input = self._review_input_in(session=session, job_id=key.job_id)
        sheet = next(
            (
                sheet
                for sheet in stored_input.part_sheets
                if sheet.source_number == key.source_number
            ),
            None,
        )
        if sheet is None:
            return None
        score = apply_automatic_corrections(
            score=stored_input.current_version.score,
            decisions=accepted_decisions_of(stored_input.decisions),
            resolutions=stored_input.resolutions,
        ).score
        differences = differences_to_judge(
            score=score,
            sheet=sheet,
            decided_issue_ids=decided_issue_ids(stored_input.decisions),
        )
        return PartSheetDoubts(
            score=score,
            open_issues=without_confirmed_doubts(issues=differences, score=score),
            page_image_hashes=stored_input.page_image_hashes,
            sheet=sheet,
        )

    async def decide_issue(self, issue_decision: IssueDecision) -> ReviewState:
        """Accept or keep one open issue, then return the new review state.

        The issue is looked up in the check of the version the user saw, so an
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
        require_job_state_in(job=stored_input.job, allowed_states=DECIDABLE_JOB_STATES)
        _require_seen_version_is_current(
            seen_score_version=issue_decision.seen_score_version,
            current_version=stored_input.current_version.version,
        )
        check = await self._kept_or_new_check(stored_input)
        open_issues = _undecided_issues(check=check, stored_input=stored_input)
        issue = open_issue_with_id(
            open_issues=open_issues, issue_id=issue_decision.decision.issue_id
        )
        require_not_a_page_issue(issue)
        decision_to_save = _build_decision_to_save(
            issue_decision=issue_decision, issue=issue, score=stored_input.current_version.score
        )
        await anyio.to_thread.run_sync(self._save_decision, decision_to_save)
        if decision_to_save.fixed_score is not None:
            return await self.get_review_state(job_id)
        # A keep changes nothing the checks read, so there is no need to load the job again.
        input_after_keep = _with_decision(
            stored_input=stored_input, decision=decision_to_save.decision
        )
        remaining_issues = tuple(
            open_issue for open_issue in open_issues if open_issue.issue_id != issue.issue_id
        )
        return self._review_state(
            stored_input=input_after_keep, check=check, open_issues=remaining_issues
        )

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
            model_usages = AiUsageRepository(session=session).list_usage(job_id)
            PartSheetRepository(session=session).drop_checks(job_id)
            session.commit()
        return JobWithPages(job=job, pages=tuple(pages), model_usages=model_usages)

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
            model_usages = AiUsageRepository(session=session).list_usage(job_id)
            session.commit()
        return JobWithPages(job=job, pages=tuple(pages), model_usages=model_usages)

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
            require_job_state_in(job=job, allowed_states=JOB_STATES_WITH_PAGE_IMAGES)
            job_page = PageRepository(session=session).get_page(page)
        image_hash = ContentHash(sha256_hex=job_page.image_sha256)
        return self._file_store.load_page_image(image_hash=image_hash)

    def musicxml_of_score_version(self, score_version_key: ScoreVersionKey) -> bytes:
        """Return one score version of a job as MusicXML, from `ready_for_review` on.

        Raises:
            JobNotFoundError: If there is no job with the key's job id.
            JobStateConflictError: If the job has no score yet, or failed.
            ScoreVersionNotFoundError: If the job has no such score version.
        """
        job_id = score_version_key.job_id
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(job_id)
            require_job_state_in(job=job, allowed_states=JOB_STATES_WITH_A_SCORE)
            saved_version = ScoreVersionRepository(session=session).get_version(
                job_id=job_id, version=score_version_key.version
            )
            part_sheets = load_confirmed_part_sheets(session=session, job_id=job_id)
            decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
            resolutions = AiResolutionRepository(session=session).list_resolutions(job_id)
        inputs = MusicXmlInputs(
            score=saved_version.score,
            accepted_decisions=accepted_decisions_of(decisions),
            resolutions=resolutions,
            part_sheets=part_sheets,
        )
        return self.musicxml_cache.musicxml_of(job_id=job_id, inputs=inputs)

    async def _kept_or_new_check(self, stored_input: _StoredReviewInput) -> CheckResult:
        """The job's kept check if nothing it reads changed, else a new one, which is kept."""
        job_id = stored_input.job.id
        inputs = _check_inputs(stored_input)
        kept_result = self._check_cache.result_for(job_id=job_id, inputs=inputs)
        if kept_result is not None:
            return kept_result
        result = await self._score_checker.check(inputs)
        # A page image that could not be read may be readable next time, so ask again then.
        if not result.skipped_a_page:
            self._check_cache.keep_result(job_id=job_id, inputs=inputs, result=result)
        return result

    def _review_state(
        self,
        *,
        stored_input: _StoredReviewInput,
        check: CheckResult,
        open_issues: tuple[ReviewIssue, ...],
    ) -> ReviewState:
        return ReviewState(
            job_state=stored_input.job.state,
            score_version=stored_input.current_version.version,
            score=check.corrections.score,
            open_issues=self._within_case_limit(issues=open_issues, stored_input=stored_input),
            decided_count=len(stored_input.decisions),
            missing_page_numbers=stored_input.missing_page_numbers,
            corrected_element_ids=unconfirmed_corrected_element_ids(
                score=stored_input.current_version.score, decisions=stored_input.decisions
            ),
            is_checking_part_sheets=stored_input.is_checking_part_sheets,
            ai_revision=_revision_of(stored_input.resolutions),
        )

    def _within_case_limit(
        self, *, issues: tuple[ReviewIssue, ...], stored_input: _StoredReviewInput
    ) -> tuple[ReviewIssue, ...]:
        """Settle what is over the case limit, if there is one."""
        if self._check_settings.max_cases is None:
            return issues
        limit = CaseLimit(
            max_cases=self._check_settings.max_cases,
            decided_count=len(stored_input.decisions),
            unsure_issue_ids=frozenset(
                resolution.issue_id
                for resolution in stored_input.resolutions
                if resolution.is_left_to_user and resolution.issue_id is not None
            ),
        )
        return issues_within_case_limit(issues=issues, limit=limit)

    def _load_review_input(self, job_id: JobId) -> _StoredReviewInput:
        """Load the job, its current score version, missing pages and decisions in one session."""
        with self._session_factory() as session:
            return self._review_input_in(session=session, job_id=job_id)

    def _review_input_in(self, *, session: Session, job_id: JobId) -> _StoredReviewInput:
        job = JobRepository(session=session).get_job(job_id)
        require_job_state_in(job=job, allowed_states=REVIEWABLE_JOB_STATES)
        current_version = ScoreVersionRepository(session=session).get_current_version(job_id)
        part_assignment = JobRepository(session=session).get_part_assignment(job_id)
        return self._input_of_version(
            session=session,
            checked=_CheckedVersion(
                job=job, version=current_version, part_assignment=part_assignment
            ),
        )

    def _load_unsaved_input(self, reading: UnsavedReading) -> _StoredReviewInput:
        with self._session_factory() as session:
            job = JobRepository(session=session).get_job(reading.job_id)
            version = SavedScoreVersion(
                job_id=reading.job_id,
                version=FIRST_SCORE_VERSION,
                score=reading.score,
                created_at=datetime.now(tz=UTC),
            )
            return self._input_of_version(
                session=session,
                checked=_CheckedVersion(
                    job=job, version=version, part_assignment=reading.part_assignment
                ),
            )

    def _input_of_version(
        self, *, session: Session, checked: _CheckedVersion
    ) -> _StoredReviewInput:
        job_id = checked.job.id
        part_assignment = checked.part_assignment
        pages = PageRepository(session=session).list_pages(job_id)
        page_layouts = _stored_page_layouts(session=session, pages=pages)
        decisions = ReviewDecisionRepository(session=session).list_decisions(job_id)
        resolutions = AiResolutionRepository(session=session).list_resolutions(job_id)
        part_sheets = load_confirmed_part_sheets(session=session, job_id=job_id)
        is_checking_part_sheets = any(
            part_sheet.check_state is not None
            for part_sheet in PartSheetRepository(session=session).list_part_sheets(job_id)
        )
        guessed_positions: frozenset[StaffPosition] = (
            frozenset() if part_assignment is None else part_assignment.guessed_positions
        )
        missing_page_numbers = page_numbers_missing_from_score(pages)
        page_image_hashes = {
            page.page_number: ContentHash(sha256_hex=page.image_sha256)
            for page in pages
            if page.page_number not in missing_page_numbers
        }
        return _StoredReviewInput(
            job=checked.job,
            current_version=checked.version,
            missing_page_numbers=missing_page_numbers,
            decisions=decisions,
            page_image_hashes=page_image_hashes,
            guessed_positions=guessed_positions,
            survey_notice=None if part_assignment is None else part_assignment.survey_notice,
            page_layouts=page_layouts,
            part_sheets=part_sheets,
            resolutions=resolutions,
            is_checking_part_sheets=is_checking_part_sheets,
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


def _with_decision(
    *, stored_input: _StoredReviewInput, decision: RecordedDecision
) -> _StoredReviewInput:
    return replace(stored_input, decisions=(*stored_input.decisions, decision))


def _check_inputs(stored_input: _StoredReviewInput) -> CheckInputs:
    return CheckInputs(
        score=stored_input.current_version.score,
        accepted_decisions=accepted_decisions_of(stored_input.decisions),
        missing_page_numbers=stored_input.missing_page_numbers,
        page_image_hashes=stored_input.page_image_hashes,
        page_layouts=stored_input.page_layouts,
        guessed_positions=stored_input.guessed_positions,
        survey_notice=stored_input.survey_notice,
        part_sheets=stored_input.part_sheets,
        resolutions=stored_input.resolutions,
    )


def _undecided_issues(
    *, check: CheckResult, stored_input: _StoredReviewInput
) -> tuple[ReviewIssue, ...]:
    decided_ids = decided_issue_ids(stored_input.decisions)
    return tuple(issue for issue in check.issues if issue.issue_id not in decided_ids)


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
    """Apply the chosen fix and record exactly the edits that were applied."""
    fix = suggested_fix_to_accept(issue, fix_index=issue_decision.decision.fix_index)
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


def _stored_page_layouts(*, session: Session, pages: list[JobPage]) -> dict[int, PageLayout]:
    page_repository = PageRepository(session=session)
    page_layouts: dict[int, PageLayout] = {}
    for page in pages:
        page_layout = page_repository.get_page_layout(page_key_of(page))
        if page_layout is not None:
            page_layouts[page.page_number] = page_layout
    return page_layouts

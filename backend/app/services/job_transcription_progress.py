"""Where the worker keeps a job's reading progress: the token count and the page statuses.

Both write to the database at once, each in its own committed transaction, so the sheet budget
holds across crashes and page retries, and the user sees each page's status while the job runs
(see "Tokens used" and the worker in docs/spec/modules/jobs-and-storage.md).
"""

from typing import assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs import Job, JobId, PageStatus
from app.domain.pages import FailedPage
from app.llm.client import LlmTokenUsage
from app.llm.transcription.sheet_budget import InMemorySheetBudget
from app.services.sheet_arrangement import ReadSheetPage
from app.storage.job_repository import JobRepository
from app.storage.page_repository import PageKey, PageRepository


class JobTokenBudget:
    """A `SheetBudget` that adds every attempt's tokens to the job's `tokens_used` at once.

    It starts from the tokens the job used before, for example before a crash, so a re-run
    never gets a fresh budget.
    """

    def __init__(
        self, *, job: Job, session_factory: sessionmaker[Session], token_limit: int
    ) -> None:
        """Create the budget of `job`.

        Args:
            job: The job whose tokens are counted, as loaded just before reading starts.
            session_factory: Opens the sessions that store the token count.
            token_limit: Tokens the job may use in total, failed attempts included.
        """
        self._job_id = job.id
        self._session_factory = session_factory
        self._budget_in_memory = InMemorySheetBudget(
            token_limit=token_limit, tokens_already_used=job.tokens_used
        )

    def has_tokens_left(self) -> bool:
        """Whether the job used fewer tokens than the limit."""
        return self._budget_in_memory.has_tokens_left()

    def record_usage(self, *, usage: LlmTokenUsage) -> None:
        """Count the attempt's tokens and add them to the job in a committed transaction."""
        self._budget_in_memory.record_usage(usage=usage)
        _add_tokens_to_job(session_factory=self._session_factory, job_id=self._job_id, usage=usage)


class PageRetryTokenBudget:
    """A `SheetBudget` of one page retry that still adds every attempt's tokens to the job.

    A retry starts from 0 with its own limit, `page_retry_token_limit`, so a page that failed
    because the sheet budget ran out can be read again. The job's `tokens_used` keeps counting
    everything the job spent.
    """

    def __init__(
        self, *, job_id: JobId, session_factory: sessionmaker[Session], token_limit: int
    ) -> None:
        """Create the budget of one retry of a page of `job_id`.

        Args:
            job_id: The job whose `tokens_used` the attempts are added to.
            session_factory: Opens the sessions that store the token count.
            token_limit: Tokens this retry may use, failed attempts included.
        """
        self._job_id = job_id
        self._session_factory = session_factory
        self._budget_in_memory = InMemorySheetBudget(token_limit=token_limit, tokens_already_used=0)

    def has_tokens_left(self) -> bool:
        """Whether this retry used fewer tokens than its limit."""
        return self._budget_in_memory.has_tokens_left()

    def record_usage(self, *, usage: LlmTokenUsage) -> None:
        """Count the attempt's tokens and add them to the job in a committed transaction."""
        self._budget_in_memory.record_usage(usage=usage)
        _add_tokens_to_job(session_factory=self._session_factory, job_id=self._job_id, usage=usage)


def _add_tokens_to_job(
    *, session_factory: sessionmaker[Session], job_id: JobId, usage: LlmTokenUsage
) -> None:
    """Add the input and output tokens of one attempt to the job, in a committed transaction."""
    tokens = usage.input_tokens + usage.output_tokens
    with session_factory() as session:
        JobRepository(session=session).add_tokens_used(job_id=job_id, tokens=tokens)
        session.commit()


class JobPageProgress:
    """A `PageProgressListener` that stores each page's status: `reading`, then `ok` or `failed`."""

    def __init__(self, *, job_id: JobId, session_factory: sessionmaker[Session]) -> None:
        """Store the page statuses of `job_id` through sessions from `session_factory`."""
        self._job_id = job_id
        self._session_factory = session_factory

    def page_started(self, *, page_number: int) -> None:
        """Mark the page `reading`."""
        page_key = PageKey(job_id=self._job_id, page_number=page_number)
        with self._session_factory() as session:
            PageRepository(session=session).set_page_status(
                page=page_key, status=PageStatus.READING
            )
            session.commit()

    def page_finished(self, *, page: ReadSheetPage | FailedPage) -> None:
        """Mark the page `ok` if it was read, or `failed` with the reason if not."""
        page_key = PageKey(job_id=self._job_id, page_number=page.page_number)
        with self._session_factory() as session:
            page_repository = PageRepository(session=session)
            match page:
                case ReadSheetPage():
                    page_repository.set_page_status(page=page_key, status=PageStatus.OK)
                case FailedPage():
                    page_repository.mark_page_failed(page=page_key, failure_reason=page.reason)
                case _:
                    assert_never(page)
            session.commit()

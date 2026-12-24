"""Where the worker keeps a job's reading progress: the token count and the page statuses.

Both write to the database at once, each in its own committed transaction, so the sheet budget
holds across crashes and page retries, and the user sees each page's status while the job runs
(see "Tokens used" and the worker in docs/spec/modules/jobs-and-storage.md).
"""

from dataclasses import dataclass
from typing import assert_never

from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.ai_usage import (
    ModelTokenUsage,
)
from app.domain.jobs.job import (
    Job,
    JobId,
    PageStatus,
)
from app.domain.sheet.pages import (
    FailedPage,
)
from app.llm.calls.client import (
    LlmTokenUsage,
)
from app.llm.calls.sheet_budget import (
    InMemorySheetBudget,
)
from app.services.reading.sheet_arrangement import (
    ReadSheetPage,
)
from app.storage.repositories.ai_usage_repository import (
    AiUsageRepository,
)
from app.storage.repositories.job_repository import (
    JobRepository,
)
from app.storage.repositories.page_repository import (
    PageKey,
    PageRepository,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelTokenLimit:
    """The model a budget's calls go to, and the tokens they may use."""

    model: str
    token_limit: int


class JobTokenBudget:
    """A `SheetBudget` that adds every attempt's tokens to the job at once.

    They count in the job's `tokens_used` and, under the budget's model, in `job_ai_usage`.

    It starts from the tokens the job used before, for example before a crash, so a re-run
    never gets a fresh budget.
    """

    def __init__(
        self, *, job: Job, session_factory: sessionmaker[Session], model_limit: ModelTokenLimit
    ) -> None:
        """Create the budget of `job`.

        Args:
            job: The job whose tokens are counted, as loaded just before reading starts.
            session_factory: Opens the sessions that store the token count.
            model_limit: The model called, and the tokens the job may use in total, failed
                attempts included.
        """
        self._job_id = job.id
        self._session_factory = session_factory
        self._model = model_limit.model
        self._budget_in_memory = InMemorySheetBudget(
            token_limit=model_limit.token_limit, tokens_already_used=job.tokens_used
        )

    def has_tokens_left(self) -> bool:
        """Whether the job used fewer tokens than the limit."""
        return self._budget_in_memory.has_tokens_left()

    def record_usage(self, *, usage: LlmTokenUsage) -> None:
        """Count the attempt's tokens and add them to the job in a committed transaction."""
        self._budget_in_memory.record_usage(usage=usage)
        model_usage = ModelTokenUsage(
            model=self._model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
        )
        _add_tokens_to_job(
            session_factory=self._session_factory, job_id=self._job_id, usage=model_usage
        )


class OwnLimitTokenBudget:
    """A `SheetBudget` with a limit of its own that still adds every attempt's tokens to the job.

    Used for a page retry (`page_retry_token_limit`) and for reading a part sheet. It starts
    from 0, so a page that failed because the sheet budget ran out can be read again. The job's
    `tokens_used` keeps counting everything the job spent.
    """

    def __init__(
        self, *, job_id: JobId, session_factory: sessionmaker[Session], model_limit: ModelTokenLimit
    ) -> None:
        """Create a budget for one page retry or part sheet of `job_id`.

        Args:
            job_id: The job whose `tokens_used` the attempts are added to.
            session_factory: Opens the sessions that store the token count.
            model_limit: The model called, and the tokens this reading may use, failed attempts
                included.
        """
        self._job_id = job_id
        self._session_factory = session_factory
        self._model = model_limit.model
        self._budget_in_memory = InMemorySheetBudget(
            token_limit=model_limit.token_limit, tokens_already_used=0
        )

    def has_tokens_left(self) -> bool:
        """Whether this reading used fewer tokens than its limit."""
        return self._budget_in_memory.has_tokens_left()

    def record_usage(self, *, usage: LlmTokenUsage) -> None:
        """Count the attempt's tokens and add them to the job in a committed transaction."""
        self._budget_in_memory.record_usage(usage=usage)
        model_usage = ModelTokenUsage(
            model=self._model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
        )
        _add_tokens_to_job(
            session_factory=self._session_factory, job_id=self._job_id, usage=model_usage
        )


def _add_tokens_to_job(
    *, session_factory: sessionmaker[Session], job_id: JobId, usage: ModelTokenUsage
) -> None:
    """Add one attempt to the job's total and its model's usage, in one committed transaction."""
    tokens = usage.input_tokens + usage.output_tokens
    with session_factory() as session:
        JobRepository(session=session).add_tokens_used(job_id=job_id, tokens=tokens)
        AiUsageRepository(session=session).add_usage(job_id=job_id, usage=usage)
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

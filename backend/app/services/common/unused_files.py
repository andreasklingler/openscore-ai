"""Remove the files of something just deleted that nothing else uses."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.job import (
    JobId,
)
from app.storage.engine.file_store import (
    FileStore,
)
from app.storage.engine.job_deletion import (
    JobDeletionRepository,
    JobFiles,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class UnusedFilesContext:
    """What removing files needs, and the job they belonged to, for the log."""

    session_factory: sessionmaker[Session]
    file_store: FileStore
    job_id: JobId


def remove_unused_files(*, context: UnusedFilesContext, job_files: JobFiles) -> None:
    """Remove those of `job_files` that no job uses any more.

    Their rows are already gone, so whatever goes wrong here is only logged.
    """
    try:
        with context.session_factory() as session:
            repository = JobDeletionRepository(session=session)
            unused_files = repository.lock_and_find_unused_files(job_files)
            _remove_files(context=context, unused_files=unused_files)
    except OperationalError:
        logger.warning("Job %s: the database was busy, its files stay", context.job_id)


def _remove_files(*, context: UnusedFilesContext, unused_files: JobFiles) -> None:
    """Remove each file on its own, so one that cannot be removed does not keep the rest."""
    for pdf_hash in unused_files.pdf_hashes:
        content_hash = ContentHash(sha256_hex=pdf_hash)
        _remove_or_log(
            job_id=context.job_id,
            remove=partial(context.file_store.delete_pdf, pdf_hash=content_hash),
        )
    for image_hash in unused_files.page_image_hashes:
        content_hash = ContentHash(sha256_hex=image_hash)
        _remove_or_log(
            job_id=context.job_id,
            remove=partial(context.file_store.delete_page_image, image_hash=content_hash),
        )


def _remove_or_log(*, job_id: JobId, remove: Callable[[], None]) -> None:
    """Run `remove`; a file the system refuses to delete (e.g. still open) is only logged."""
    try:
        remove()
    except OSError as error:
        logger.warning("Job %s: a file stays after %s", job_id, type(error).__name__)

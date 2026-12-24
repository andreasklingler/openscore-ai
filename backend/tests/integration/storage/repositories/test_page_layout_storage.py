import pytest
from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session

from app.domain.jobs.job import (
    JobPageNotFoundError,
    PageFailureReason,
)
from app.domain.sheet.layout import (
    PageLayout,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)
from app.storage.repositories.page_repository import (
    PageKey,
    PageRepository,
    PreparedPage,
)
from tests.support.sample_page_layouts import smallest_page_layout_with_bar_line

NEW_JOB = NewJob(upload_file_name="etude.pdf", pdf_sha256="a" * 64)
IMAGE_SHA256 = "1" * 64


@pytest.fixture
def repository(session: Session) -> PageRepository:
    return PageRepository(session=session)


@pytest.fixture
def page(session: Session, repository: PageRepository) -> PageKey:
    job = JobRepository(session=session).create_job(NEW_JOB)
    page = PageKey(job_id=job.id, page_number=1)
    repository.save_prepared_page(PreparedPage(page=page, image_sha256=IMAGE_SHA256))
    return page


def test_prepared_page_has_no_layout(repository: PageRepository, page: PageKey) -> None:
    assert repository.get_page_layout(page) is None


def test_saved_layout_is_read_back_from_the_database(
    session: Session, repository: PageRepository, page: PageKey
) -> None:
    page_layout = smallest_page_layout_with_bar_line()
    repository.save_page_layout(page=page, page_layout=page_layout)
    session.commit()
    session.expunge_all()

    assert repository.get_page_layout(page) == page_layout


def test_saving_a_layout_again_replaces_it(repository: PageRepository, page: PageKey) -> None:
    repository.save_page_layout(page=page, page_layout=smallest_page_layout_with_bar_line())
    layout_without_staves = PageLayout(systems=(), bar_lines_were_searched=True)

    repository.save_page_layout(page=page, page_layout=layout_without_staves)

    assert repository.get_page_layout(page) == layout_without_staves


def test_preparing_a_page_again_drops_its_layout(repository: PageRepository, page: PageKey) -> None:
    repository.save_page_layout(page=page, page_layout=smallest_page_layout_with_bar_line())

    repository.save_prepared_page(PreparedPage(page=page, image_sha256=IMAGE_SHA256))

    assert repository.get_page_layout(page) is None


def test_queueing_a_page_retry_keeps_the_layout(repository: PageRepository, page: PageKey) -> None:
    page_layout = smallest_page_layout_with_bar_line()
    repository.save_page_layout(page=page, page_layout=page_layout)
    repository.mark_page_failed(page=page, failure_reason=PageFailureReason.REFUSED)

    repository.queue_page_retry(page)

    assert repository.get_page_layout(page) == page_layout


def test_listing_pages_does_not_load_their_layouts(
    session: Session, repository: PageRepository, page: PageKey
) -> None:
    repository.save_page_layout(page=page, page_layout=smallest_page_layout_with_bar_line())
    session.expunge_all()
    executed_queries: list[str] = []

    def record_query(execute_state: ORMExecuteState) -> None:
        executed_queries.append(str(execute_state.statement))

    event.listen(session, "do_orm_execute", record_query)
    repository.list_pages(page.job_id)

    assert len(executed_queries) == 1
    assert "image_sha256" in executed_queries[0]
    assert "page_layout_json" not in executed_queries[0]


def test_reading_the_layout_of_an_unknown_page_raises_not_found(
    repository: PageRepository, page: PageKey
) -> None:
    missing_page = PageKey(job_id=page.job_id, page_number=7)

    with pytest.raises(JobPageNotFoundError):
        repository.get_page_layout(missing_page)


def test_saving_the_layout_of_an_unknown_page_raises_not_found(
    repository: PageRepository, page: PageKey
) -> None:
    missing_page = PageKey(job_id=page.job_id, page_number=7)
    page_layout = smallest_page_layout_with_bar_line()

    with pytest.raises(JobPageNotFoundError):
        repository.save_page_layout(page=missing_page, page_layout=page_layout)

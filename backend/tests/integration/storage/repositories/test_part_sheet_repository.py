from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.job import (
    JobId,
    JobNotFoundError,
    JobStateConflictError,
)
from app.domain.jobs.part_sheet import (
    PartSheetKey,
    PartSheetNotFoundError,
    PartSheetState,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.model.source_scores import (
    score_as_source,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.storage.engine.job_deletion import (
    JobDeletionRepository,
)
from app.storage.engine.tables import (
    PartSheetRow,
)
from app.storage.repositories.job_repository import (
    JobRepository,
    NewJob,
)
from app.storage.repositories.part_sheet_repository import (
    NewPartSheet,
    PartSheetRepository,
)
from tests.support.sample_scores import score_with_every_field

SCORE_HASH = "a" * 64
PART_SHEET_HASH = "b" * 64
IMAGE_HASH = "c" * 64


def new_job_id(session: Session) -> JobId:
    new_job = NewJob(upload_file_name="choir.pdf", pdf_sha256=SCORE_HASH)
    return JobRepository(session=session).create_job(new_job).id


def add_sheet(*, session: Session, job_id: JobId) -> PartSheetKey:
    new_part_sheet = NewPartSheet(
        job_id=job_id, upload_file_name="soprano.pdf", pdf_sha256=PART_SHEET_HASH
    )
    part_sheet = PartSheetRepository(session=session).add_part_sheet(new_part_sheet)
    return PartSheetKey(job_id=job_id, source_number=part_sheet.source_number)


def test_part_sheets_count_from_two(session: Session) -> None:
    job_id = new_job_id(session)

    add_sheet(session=session, job_id=job_id)
    add_sheet(session=session, job_id=job_id)

    part_sheets = PartSheetRepository(session=session).list_part_sheets(job_id)
    assert [part_sheet.source_number for part_sheet in part_sheets] == [2, 3]


def test_the_number_of_a_removed_sheet_is_not_used_again(session: Session) -> None:
    job_id = new_job_id(session)
    repository = PartSheetRepository(session=session)
    repository.delete_part_sheet(add_sheet(session=session, job_id=job_id))

    key = add_sheet(session=session, job_id=job_id)

    assert key.source_number == 3


def test_adding_a_sheet_to_an_unknown_job_fails(session: Session) -> None:
    with pytest.raises(JobNotFoundError):
        add_sheet(session=session, job_id=JobId(UUID(int=5)))


def test_a_removed_sheet_is_not_found(session: Session) -> None:
    key = add_sheet(session=session, job_id=new_job_id(session))
    repository = PartSheetRepository(session=session)

    repository.delete_part_sheet(key)

    with pytest.raises(PartSheetNotFoundError):
        repository.get_part_sheet(key)


def test_page_images_set_the_page_count(session: Session) -> None:
    key = add_sheet(session=session, job_id=new_job_id(session))
    repository = PartSheetRepository(session=session)

    repository.save_page_images(key=key, image_hashes=[IMAGE_HASH, PART_SHEET_HASH])

    assert repository.get_part_sheet(key).page_count == 2
    assert repository.list_page_image_hashes(key) == (IMAGE_HASH, PART_SHEET_HASH)


def test_the_read_score_comes_back_as_it_was_saved(session: Session) -> None:
    key = add_sheet(session=session, job_id=new_job_id(session))
    repository = PartSheetRepository(session=session)
    score = score_as_source(score=score_with_every_field(), source_number=key.source_number)

    part_sheet = repository.save_read_score(key=key, score=score)

    assert part_sheet.state is PartSheetState.READ
    assert repository.get_read_score(key) == score


def test_an_unmarked_score_is_not_stored_for_a_sheet(session: Session) -> None:
    key = add_sheet(session=session, job_id=new_job_id(session))

    with pytest.raises(InvalidDomainValueError):
        PartSheetRepository(session=session).save_read_score(
            key=key, score=score_with_every_field()
        )


def test_the_confirmed_part_is_kept(session: Session) -> None:
    key = add_sheet(session=session, job_id=new_job_id(session))
    repository = PartSheetRepository(session=session)

    repository.set_matched_part(key=key, part_id=ElementId("P1"))

    assert repository.get_part_sheet(key).matched_part_id == "P1"


def test_deleting_a_job_removes_its_sheets_and_names_their_files(session: Session) -> None:
    job_id = new_job_id(session)
    key = add_sheet(session=session, job_id=job_id)
    PartSheetRepository(session=session).save_page_images(key=key, image_hashes=[IMAGE_HASH])

    job_files = JobDeletionRepository(session=session).delete_job(job_id)

    assert job_files.pdf_hashes == {SCORE_HASH, PART_SHEET_HASH}
    assert job_files.page_image_hashes == {IMAGE_HASH}


def test_files_another_jobs_part_sheet_uses_stay(session: Session) -> None:
    deleted_job_id = new_job_id(session)
    add_sheet(session=session, job_id=deleted_job_id)
    add_sheet(session=session, job_id=new_job_id(session))
    deletion = JobDeletionRepository(session=session)

    unused_files = deletion.lock_and_find_unused_files(deletion.delete_job(deleted_job_id))

    assert unused_files.pdf_hashes == frozenset()


def test_a_job_cannot_be_deleted_while_a_part_sheet_is_read(session: Session) -> None:
    job_id = new_job_id(session)
    key = add_sheet(session=session, job_id=job_id)
    row = session.get_one(PartSheetRow, (job_id, key.source_number))
    row.state = PartSheetState.READING
    session.flush()

    with pytest.raises(JobStateConflictError, match="part sheet"):
        JobDeletionRepository(session=session).delete_job(job_id)


def test_a_part_sheet_cannot_be_removed_while_it_is_read(session: Session) -> None:
    key = add_sheet(session=session, job_id=new_job_id(session))
    row = session.get_one(PartSheetRow, (key.job_id, key.source_number))
    row.state = PartSheetState.READING
    session.flush()

    with pytest.raises(JobStateConflictError, match="being read"):
        PartSheetRepository(session=session).delete_part_sheet(key)

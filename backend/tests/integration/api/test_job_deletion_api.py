from http import HTTPStatus
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.jobs import (
    JobListResponse,
    JobResponse,
)
from app.core.config import (
    AppSettings,
)
from app.domain.jobs.ai_usage import (
    ModelTokenUsage,
)
from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.job import (
    DELETABLE_JOB_STATES,
    JobState,
)
from app.domain.shared.errors import (
    ErrorCode,
)
from app.main import (
    create_app,
)
from app.storage.engine.file_store import (
    FileStore,
)
from app.storage.engine.job_deletion import (
    JobDeletionRepository,
    JobFiles,
)
from app.storage.repositories.ai_usage_repository import (
    AiUsageRepository,
)
from tests.integration.api.stored_jobs import StoredJobs, read_error_code
from tests.support.sample_pdfs import pdf_with_ink_pages
from tests.support.sample_scores import smallest_score

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def upload_pdf(*, client: TestClient, pdf_bytes: bytes) -> JobResponse:
    uploaded_file = ("etude.pdf", pdf_bytes, "application/pdf")
    response = client.post(JOBS_URL, files={"file": uploaded_file})
    return JobResponse.model_validate_json(response.content)


def listed_job_ids(client: TestClient) -> list[str]:
    job_list = JobListResponse.model_validate_json(client.get(JOBS_URL).content)
    return [str(job.id) for job in job_list.jobs]


def stored_files(*, app_settings: AppSettings, folder_name: str) -> list[Path]:
    return list((app_settings.data_directory / folder_name).glob("*"))


def test_deleting_an_upload_removes_the_job_and_its_pdf(
    client: TestClient, app_settings: AppSettings
) -> None:
    job = upload_pdf(client=client, pdf_bytes=pdf_with_ink_pages(page_count=1))

    response = client.delete(f"{JOBS_URL}/{job.id}")

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert listed_job_ids(client) == []
    assert stored_files(app_settings=app_settings, folder_name="pdfs") == []


def test_deleting_a_reviewed_job_removes_its_data_and_page_images(
    client: TestClient, app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=smallest_score())
    stored_jobs.set_job_state(job=job, state=JobState.REVIEWED)
    with stored_jobs.session_factory() as session:
        usage = ModelTokenUsage(model="test-model", input_tokens=10, output_tokens=5)
        AiUsageRepository(session=session).add_usage(job_id=job.id, usage=usage)
        session.commit()

    response = client.delete(f"{JOBS_URL}/{job.id}")

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert client.get(f"{JOBS_URL}/{job.id}").status_code == HTTPStatus.NOT_FOUND
    assert stored_files(app_settings=app_settings, folder_name="pages") == []


def test_files_that_another_job_uses_are_kept(
    client: TestClient, app_settings: AppSettings, stored_jobs: StoredJobs
) -> None:
    deleted_job = stored_jobs.create_job_with_pages(state=JobState.REVIEWED)
    kept_job = stored_jobs.create_job_with_pages(state=JobState.REVIEWED)

    client.delete(f"{JOBS_URL}/{deleted_job.id}")

    assert listed_job_ids(client) == [str(kept_job.id)]
    assert len(stored_files(app_settings=app_settings, folder_name="pages")) == 2


@pytest.mark.parametrize("state", sorted(set(JobState) - DELETABLE_JOB_STATES))
def test_a_job_the_worker_is_busy_with_cannot_be_deleted(
    client: TestClient, stored_jobs: StoredJobs, state: JobState
) -> None:
    job = stored_jobs.create_job_with_pages(state=state)

    response = client.delete(f"{JOBS_URL}/{job.id}")

    assert response.status_code == HTTPStatus.CONFLICT
    assert read_error_code(response.content) is ErrorCode.JOB_STATE_CONFLICT
    assert listed_job_ids(client) == [str(job.id)]


def test_deleting_a_failed_job_works(client: TestClient, stored_jobs: StoredJobs) -> None:
    job = stored_jobs.create_job()
    stored_jobs.fail_job(job)

    response = client.delete(f"{JOBS_URL}/{job.id}")

    assert response.status_code == HTTPStatus.NO_CONTENT


def test_deleting_an_unknown_job_answers_not_found(client: TestClient) -> None:
    response = client.delete(f"{JOBS_URL}/{UNKNOWN_JOB_ID}")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert read_error_code(response.content) is ErrorCode.NOT_FOUND


def test_a_file_that_cannot_be_removed_does_not_undo_the_deletion(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = upload_pdf(client=client, pdf_bytes=pdf_with_ink_pages(page_count=1))

    def fail_to_delete(file_store: FileStore, **_hashes: object) -> None:
        raise PermissionError

    monkeypatch.setattr(FileStore, "delete_pdf", fail_to_delete)

    response = client.delete(f"{JOBS_URL}/{job.id}")

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert listed_job_ids(client) == []


def test_a_pdf_that_another_job_uses_is_kept(client: TestClient, app_settings: AppSettings) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=1)
    deleted_job = upload_pdf(client=client, pdf_bytes=pdf_bytes)
    upload_pdf(client=client, pdf_bytes=pdf_bytes)

    client.delete(f"{JOBS_URL}/{deleted_job.id}")

    assert len(stored_files(app_settings=app_settings, folder_name="pdfs")) == 1


def test_one_file_that_cannot_be_removed_does_not_keep_the_others(
    client: TestClient,
    app_settings: AppSettings,
    stored_jobs: StoredJobs,
) -> None:
    job = stored_jobs.create_job_with_pages(state=JobState.REVIEWED)
    delete_page_image = FileStore.delete_page_image
    refused_hashes: list[ContentHash] = []

    def refuse_the_first_image(file_store: FileStore, *, image_hash: ContentHash) -> None:
        if not refused_hashes:
            refused_hashes.append(image_hash)
            raise PermissionError
        delete_page_image(file_store, image_hash=image_hash)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(FileStore, "delete_page_image", refuse_the_first_image)
        client.delete(f"{JOBS_URL}/{job.id}")

    assert len(stored_files(app_settings=app_settings, folder_name="pages")) == 1


def test_a_busy_database_after_the_deletion_only_keeps_the_files(
    client: TestClient, app_settings: AppSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = upload_pdf(client=client, pdf_bytes=pdf_with_ink_pages(page_count=1))

    def be_busy(repository: JobDeletionRepository, job_files: JobFiles) -> JobFiles:
        raise OperationalError(statement=None, params=None, orig=TimeoutError())

    monkeypatch.setattr(JobDeletionRepository, "lock_and_find_unused_files", be_busy)

    response = client.delete(f"{JOBS_URL}/{job.id}")

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert len(stored_files(app_settings=app_settings, folder_name="pdfs")) == 1

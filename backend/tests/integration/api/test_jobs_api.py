from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.api.error_responses import ErrorResponse
from app.api.jobs import JobListResponse, JobResponse
from app.core.config import AppSettings
from app.domain.content_hash import content_hash_of_bytes
from app.domain.errors import ErrorCode
from app.domain.jobs import JobState
from app.main import create_app
from app.storage.file_store import FileStore
from tests.sample_pdfs import pdf_with_an_oversized_page, pdf_with_ink_pages

JOBS_URL = "/api/v1/jobs"
UNKNOWN_JOB_ID = "00000000-0000-4000-8000-000000000099"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


def post_upload(*, client: TestClient, file_name: str, content: bytes) -> Response:
    uploaded_file = (file_name, content, "application/pdf")
    return client.post(JOBS_URL, files={"file": uploaded_file})


def upload_sample_pdf(*, client: TestClient, file_name: str) -> JobResponse:
    pdf_bytes = pdf_with_ink_pages(page_count=1)
    response = post_upload(client=client, file_name=file_name, content=pdf_bytes)
    return JobResponse.model_validate_json(response.content)


def test_upload_creates_an_uploaded_job_without_pages(client: TestClient) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=2)

    response = post_upload(client=client, file_name="etude.pdf", content=pdf_bytes)

    assert response.status_code == HTTPStatus.CREATED
    job = JobResponse.model_validate_json(response.content)
    assert job.upload_file_name == "etude.pdf"
    assert job.state is JobState.UPLOADED
    assert job.failure_reason is None
    assert job.pages == []


def test_get_job_returns_the_uploaded_job(client: TestClient) -> None:
    uploaded_job = upload_sample_pdf(client=client, file_name="etude.pdf")

    response = client.get(f"{JOBS_URL}/{uploaded_job.id}")

    assert response.status_code == HTTPStatus.OK
    assert JobResponse.model_validate_json(response.content) == uploaded_job


def test_jobs_are_listed_newest_first(client: TestClient) -> None:
    older_job = upload_sample_pdf(client=client, file_name="first.pdf")
    newer_job = upload_sample_pdf(client=client, file_name="second.pdf")

    response = client.get(JOBS_URL)

    assert response.status_code == HTTPStatus.OK
    job_list = JobListResponse.model_validate_json(response.content)
    assert [job.id for job in job_list.jobs] == [newer_job.id, older_job.id]


def test_get_unknown_job_answers_not_found(client: TestClient) -> None:
    response = client.get(f"{JOBS_URL}/{UNKNOWN_JOB_ID}")

    assert response.status_code == HTTPStatus.NOT_FOUND
    error = ErrorResponse.model_validate_json(response.content)
    assert error.error.code is ErrorCode.NOT_FOUND


def test_upload_rejects_a_file_that_is_not_a_pdf(client: TestClient) -> None:
    response = post_upload(client=client, file_name="notes.pdf", content=b"plain text")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    error = ErrorResponse.model_validate_json(response.content)
    assert error.error.code is ErrorCode.INVALID_UPLOAD


def test_upload_stores_the_pdf_in_the_file_store(
    client: TestClient, app_settings: AppSettings
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=1)

    post_upload(client=client, file_name="etude.pdf", content=pdf_bytes)

    file_store = FileStore(data_directory=app_settings.data_directory)
    pdf_hash = content_hash_of_bytes(pdf_bytes)
    assert file_store.load_pdf(pdf_hash=pdf_hash) == pdf_bytes


def test_upload_accepts_a_pdf_with_exactly_the_page_limit(
    client: TestClient, app_settings: AppSettings
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=app_settings.max_upload_pages)

    response = post_upload(client=client, file_name="etude.pdf", content=pdf_bytes)

    assert response.status_code == HTTPStatus.CREATED


def test_upload_rejects_a_page_too_large_to_render(client: TestClient) -> None:
    response = post_upload(
        client=client, file_name="poster.pdf", content=pdf_with_an_oversized_page()
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    error = ErrorResponse.model_validate_json(response.content)
    assert error.error.code is ErrorCode.INVALID_UPLOAD


def test_upload_rejects_a_pdf_with_too_many_pages(
    client: TestClient, app_settings: AppSettings
) -> None:
    pdf_bytes = pdf_with_ink_pages(page_count=app_settings.max_upload_pages + 1)

    response = post_upload(client=client, file_name="etude.pdf", content=pdf_bytes)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    error = ErrorResponse.model_validate_json(response.content)
    assert error.error.code is ErrorCode.INVALID_UPLOAD


def test_upload_rejects_a_file_larger_than_the_limit(
    client: TestClient, app_settings: AppSettings
) -> None:
    too_large_content = b"%PDF-" + b"0" * app_settings.max_upload_bytes

    response = post_upload(client=client, file_name="etude.pdf", content=too_large_content)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    error = ErrorResponse.model_validate_json(response.content)
    assert error.error.code is ErrorCode.INVALID_UPLOAD


def test_rejected_upload_creates_no_job(client: TestClient) -> None:
    post_upload(client=client, file_name="notes.pdf", content=b"plain text")

    response = client.get(JOBS_URL)

    assert JobListResponse.model_validate_json(response.content).jobs == []

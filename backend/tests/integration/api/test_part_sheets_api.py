from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.core.config import AppSettings
from app.main import create_app
from tests.sample_pdfs import pdf_with_ink_pages


@pytest.fixture
def client(app_settings: AppSettings) -> Iterator[TestClient]:
    with TestClient(create_app(settings=app_settings)) as test_client:
        yield test_client


def upload_job(client: TestClient) -> str:
    files = {"file": ("choir.pdf", pdf_with_ink_pages(page_count=1), "application/pdf")}
    return client.post("/api/v1/jobs", files=files).json()["id"]


def upload_part_sheet(*, client: TestClient, job_id: str, content: bytes) -> Response:
    files = {"file": ("soprano.pdf", content, "application/pdf")}
    return client.post(f"/api/v1/jobs/{job_id}/part-sheets", files=files)


def test_an_uploaded_part_sheet_is_listed_and_waits_to_be_read(client: TestClient) -> None:
    job_id = upload_job(client)

    upload_part_sheet(client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=2))

    listed = client.get(f"/api/v1/jobs/{job_id}/part-sheets").json()["part_sheets"]
    assert [(sheet["source_number"], sheet["state"]) for sheet in listed] == [(2, "uploaded")]


def test_a_file_that_is_no_pdf_is_refused(client: TestClient) -> None:
    job_id = upload_job(client)

    response = upload_part_sheet(client=client, job_id=job_id, content=b"not a pdf")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_upload"


def test_a_part_sheet_of_an_unknown_job_is_not_found(client: TestClient) -> None:
    unknown_job = "00000000-0000-4000-8000-000000000009"

    response = client.get(f"/api/v1/jobs/{unknown_job}/part-sheets")

    assert response.status_code == 404


def test_removing_a_part_sheet_removes_its_file(
    client: TestClient, app_settings: AppSettings
) -> None:
    job_id = upload_job(client)
    upload_part_sheet(client=client, job_id=job_id, content=pdf_with_ink_pages(page_count=2))
    stored_files = app_settings.data_directory.rglob("*.pdf")
    file_count_with_sheet = len(list(stored_files))

    response = client.delete(f"/api/v1/jobs/{job_id}/part-sheets/2")

    assert response.status_code == 204
    assert len(list(app_settings.data_directory.rglob("*.pdf"))) == file_count_with_sheet - 1
    assert client.get(f"/api/v1/jobs/{job_id}/part-sheets").json() == {"part_sheets": []}

import io
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import AppSettings
from app.main import create_app
from tests.integration.api.test_part_sheets_api import run_worker_once, upload_job


@pytest.fixture
def client(app_settings: AppSettings) -> Iterator[TestClient]:
    with TestClient(create_app(settings=app_settings)) as test_client:
        yield test_client


def picture_with_ink(picture_format: str) -> bytes:
    picture = Image.new("RGB", (300, 200), "white")
    picture.paste("black", (20, 20, 280, 40))
    content = io.BytesIO()
    picture.save(content, format=picture_format)
    return content.getvalue()


@pytest.mark.parametrize("picture_format", ["JPEG", "PNG"])
def test_a_picture_is_read_as_a_scan_of_one_page(
    client: TestClient, app_settings: AppSettings, picture_format: str
) -> None:
    job_id = upload_job(client)
    run_worker_once(app_settings)
    files = {"file": ("photo", picture_with_ink(picture_format), "image/*")}

    response = client.post(f"/api/v1/jobs/{job_id}/part-sheets", files=files)
    run_worker_once(app_settings)

    assert response.status_code == 201
    (sheet,) = client.get(f"/api/v1/jobs/{job_id}/part-sheets").json()["part_sheets"]
    assert (sheet["state"], sheet["page_count"]) == ("read", 1)


def test_a_broken_picture_is_refused(client: TestClient) -> None:
    job_id = upload_job(client)
    files = {"file": ("photo.png", picture_with_ink("PNG")[:40], "image/png")}

    response = client.post(f"/api/v1/jobs/{job_id}/part-sheets", files=files)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_upload"

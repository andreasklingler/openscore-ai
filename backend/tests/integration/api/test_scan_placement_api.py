from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.core.config import AppSettings
from app.main import create_app
from tests.integration.api.test_part_sheets_api import (
    job_with_a_read_part_sheet,
    run_worker_once,
    upload_part_sheet,
)
from tests.support.sample_pdfs import pdf_with_ink_pages


@pytest.fixture
def client(app_settings: AppSettings) -> Iterator[TestClient]:
    with TestClient(create_app(settings=app_settings)) as test_client:
        yield test_client


@pytest.fixture
def scan_url(client: TestClient, app_settings: AppSettings) -> str:
    job_id = job_with_a_read_part_sheet(client=client, app_settings=app_settings)
    return f"/api/v1/jobs/{job_id}/part-sheets/2"


def add_after_the_last_bar(*, client: TestClient, scan_url: str) -> Response:
    suggested = client.get(f"{scan_url}/placement").json()
    page = {
        "page_number": 1,
        "first_bar_index": suggested["score_bar_count"],
        "replaced_bar_count": 0,
    }
    body = {"score_version": suggested["score_version"], "pages": [page]}
    return client.post(f"{scan_url}/placement", json=body)


def job_url_of(scan_url: str) -> str:
    return scan_url.removesuffix("/part-sheets/2")


def test_a_read_scan_comes_with_a_suggestion_per_page(client: TestClient, scan_url: str) -> None:
    suggested = client.get(f"{scan_url}/placement").json()

    assert suggested["can_be_added"]
    assert [page["page_number"] for page in suggested["pages"]] == [1, 2]


def test_an_added_scan_adds_bars_and_pages_to_the_job(client: TestClient, scan_url: str) -> None:
    bar_count = client.get(f"{scan_url}/placement").json()["score_bar_count"]

    response = add_after_the_last_bar(client=client, scan_url=scan_url)

    assert response.status_code == 204
    assert client.get(f"{scan_url}/placement").json()["score_bar_count"] > bar_count
    assert client.get(job_url_of(scan_url)).json()["page_count"] == 3
    assert client.get(f"{job_url_of(scan_url)}/pages/3/image").status_code == 200
    history = client.get(f"{job_url_of(scan_url)}/history").json()["entries"]
    assert history[0]["author"] == "scan"


def test_a_removed_scan_leaves_the_score_as_it_was(client: TestClient, scan_url: str) -> None:
    before = client.get(f"{scan_url}/placement").json()
    add_after_the_last_bar(client=client, scan_url=scan_url)
    added = client.get(f"{scan_url}/placement").json()

    response = client.delete(f"{scan_url}/placement?score_version={added['score_version']}")

    assert response.status_code == 204
    after = client.get(f"{scan_url}/placement").json()
    assert after["score_bar_count"] == before["score_bar_count"]


def test_a_scan_in_the_score_cannot_be_added_again(client: TestClient, scan_url: str) -> None:
    add_after_the_last_bar(client=client, scan_url=scan_url)

    response = add_after_the_last_bar(client=client, scan_url=scan_url)

    assert response.status_code == 409


def test_a_scan_in_the_score_cannot_be_deleted(client: TestClient, scan_url: str) -> None:
    add_after_the_last_bar(client=client, scan_url=scan_url)

    response = client.delete(scan_url)

    assert response.status_code == 409


def test_a_scan_that_was_never_added_cannot_be_taken_out(client: TestClient, scan_url: str) -> None:
    response = client.delete(f"{scan_url}/placement?score_version=1")

    assert response.status_code == 409


def test_a_scan_in_the_score_cannot_be_matched_to_a_part(client: TestClient, scan_url: str) -> None:
    add_after_the_last_bar(client=client, scan_url=scan_url)

    response = client.put(f"{scan_url}/part", json={"part_id": "P1"})

    assert response.status_code == 409


def test_a_scan_that_checks_a_part_cannot_be_added(client: TestClient, scan_url: str) -> None:
    client.put(f"{scan_url}/part", json={"part_id": "P1"})

    response = add_after_the_last_bar(client=client, scan_url=scan_url)

    assert response.status_code == 409


def test_a_score_changed_in_the_meantime_is_not_overwritten(
    client: TestClient, scan_url: str
) -> None:
    page = {"page_number": 1, "first_bar_index": 0, "replaced_bar_count": 0}

    response = client.post(f"{scan_url}/placement", json={"score_version": 99, "pages": [page]})

    assert response.status_code == 409


def test_no_page_is_read_again_once_a_scan_was_added(client: TestClient, scan_url: str) -> None:
    add_after_the_last_bar(client=client, scan_url=scan_url)

    response = client.post(f"{job_url_of(scan_url)}/pages/1/retry")

    assert response.status_code == 409
    assert "scan was added" in response.json()["error"]["message"]


def test_only_the_scan_added_last_can_be_taken_out(
    client: TestClient, app_settings: AppSettings, scan_url: str
) -> None:
    add_after_the_last_bar(client=client, scan_url=scan_url)
    content = pdf_with_ink_pages(page_count=1)
    upload_part_sheet(client=client, job_id=scan_url.split("/")[4], content=content)
    run_worker_once(app_settings)
    second_url = f"{job_url_of(scan_url)}/part-sheets/3"
    add_after_the_last_bar(client=client, scan_url=second_url)
    version = client.get(f"{scan_url}/placement").json()["score_version"]

    response = client.delete(f"{scan_url}/placement?score_version={version}")

    assert response.status_code == 409
    assert client.delete(f"{second_url}/placement?score_version={version}").status_code == 204

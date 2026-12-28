"""The review screen and the download share one MusicXML file per score."""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.domain.jobs.job import Job
from app.domain.score.model.score import Score
from app.exporters.musicxml.part_rewrite import WrittenScore
from app.main import create_app
from app.services.common import musicxml_cache
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import score_with_a_tie_into_a_rest

TIE_ISSUE_ID = "tie_target:P1-pg1-m1-v1-e1:tie"


@pytest.fixture
def client(app_settings: AppSettings) -> TestClient:
    return TestClient(create_app(settings=app_settings))


@pytest.fixture
def written_scores(monkeypatch: pytest.MonkeyPatch) -> list[Score]:
    scores: list[Score] = []
    write_musicxml = musicxml_cache.musicxml_from_score

    def counted_write(score: Score) -> bytes:
        scores.append(score)
        return write_musicxml(score)

    rewrite_musicxml = musicxml_cache.musicxml_from_earlier_writing

    def counted_rewrite(*, earlier: WrittenScore, score: Score) -> bytes:
        scores.append(score)
        return rewrite_musicxml(earlier=earlier, score=score)

    monkeypatch.setattr(musicxml_cache, "musicxml_from_score", counted_write)
    monkeypatch.setattr(musicxml_cache, "musicxml_from_earlier_writing", counted_rewrite)
    return scores


def test_the_shown_file_is_downloaded_without_writing_it_again(
    client: TestClient, stored_jobs: StoredJobs, written_scores: list[Score]
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    shown = client.get(f"/api/v1/jobs/{job.id}/score.musicxml?version=1")
    downloaded = client.get(f"/api/v1/jobs/{job.id}/export/musicxml")

    assert downloaded.content == shown.content
    assert len(written_scores) == 1


def decide_between_two_downloads(*, client: TestClient, job: Job, kind: str) -> None:
    decision = {"issue_id": TIE_ISSUE_ID, "kind": kind, "score_version": 1}
    client.get(f"/api/v1/jobs/{job.id}/export/musicxml")
    decided = client.post(f"/api/v1/jobs/{job.id}/decisions", json=decision)
    assert decided.status_code == HTTPStatus.OK
    client.get(f"/api/v1/jobs/{job.id}/export/musicxml")


def test_a_kept_issue_does_not_write_the_file_again(
    client: TestClient, stored_jobs: StoredJobs, written_scores: list[Score]
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    decide_between_two_downloads(client=client, job=job, kind="keep")

    assert len(written_scores) == 1


def test_an_accepted_fix_writes_the_file_again(
    client: TestClient, stored_jobs: StoredJobs, written_scores: list[Score]
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    decide_between_two_downloads(client=client, job=job, kind="accept")

    assert len(written_scores) == 2

"""The review screen and the download share one MusicXML file per score."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppSettings
from app.domain.score.score import Score
from app.main import create_app
from app.services import musicxml_cache
from tests.integration.api.stored_jobs import StoredJobs
from tests.sample_scores import score_with_a_tie_into_a_rest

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

    monkeypatch.setattr(musicxml_cache, "musicxml_from_score", counted_write)
    return scores


def test_the_shown_file_is_downloaded_without_writing_it_again(
    client: TestClient, stored_jobs: StoredJobs, written_scores: list[Score]
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())

    shown = client.get(f"/api/v1/jobs/{job.id}/score.musicxml?version=1")
    downloaded = client.get(f"/api/v1/jobs/{job.id}/export/musicxml")

    assert downloaded.content == shown.content
    assert len(written_scores) == 1


@pytest.mark.parametrize(("kind", "written_count"), [("keep", 1), ("accept", 2)])
def test_only_an_accepted_fix_writes_the_file_again(
    client: TestClient,
    stored_jobs: StoredJobs,
    written_scores: list[Score],
    kind: str,
    written_count: int,
) -> None:
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_tie_into_a_rest())
    decision = {"issue_id": TIE_ISSUE_ID, "kind": kind, "score_version": 1}

    client.get(f"/api/v1/jobs/{job.id}/export/musicxml")
    client.post(f"/api/v1/jobs/{job.id}/decisions", json=decision)
    client.get(f"/api/v1/jobs/{job.id}/export/musicxml")

    assert len(written_scores) == written_count

from uuid import UUID

import pytest

from app.domain.jobs.job import JobId
from app.domain.score.model.score import Score
from app.services.common import musicxml_cache
from app.services.common.musicxml_cache import MusicXmlCache, MusicXmlInputs
from tests.support.sample_scores import score_with_a_tie_into_a_rest, smallest_score

JOB_ID = JobId(UUID("00000000-0000-4000-8000-000000000001"))


def inputs_of(score: Score) -> MusicXmlInputs:
    return MusicXmlInputs(score=score, accepted_decisions=(), resolutions=(), part_sheets=())


@pytest.fixture
def written_scores(monkeypatch: pytest.MonkeyPatch) -> list[Score]:
    scores: list[Score] = []

    def counted_write(score: Score) -> bytes:
        scores.append(score)
        return f"file {len(scores)}".encode()

    def counted_rewrite(*, earlier: object, score: Score) -> bytes:
        return counted_write(score)

    monkeypatch.setattr(musicxml_cache, "musicxml_from_score", counted_write)
    monkeypatch.setattr(musicxml_cache, "musicxml_from_earlier_writing", counted_rewrite)
    return scores


def test_an_unchanged_score_is_written_once(written_scores: list[Score]) -> None:
    cache = MusicXmlCache()

    first = cache.musicxml_of(job_id=JOB_ID, inputs=inputs_of(smallest_score()))
    second = cache.musicxml_of(job_id=JOB_ID, inputs=inputs_of(smallest_score()))

    assert (first, second, len(written_scores)) == (b"file 1", b"file 1", 1)


def test_a_changed_score_is_written_again(written_scores: list[Score]) -> None:
    cache = MusicXmlCache()

    cache.musicxml_of(job_id=JOB_ID, inputs=inputs_of(smallest_score()))
    changed = cache.musicxml_of(job_id=JOB_ID, inputs=inputs_of(score_with_a_tie_into_a_rest()))

    assert (changed, len(written_scores)) == (b"file 2", 2)

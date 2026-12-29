"""Who made each change of a score."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from app.domain.history.entries import Author, history_entries
from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import SavedScoreVersion, ScoreChangeCause, ScoreVersion
from app.domain.score.model.score import Score
from tests.support.sample_scores import score_with_a_tie_into_a_rest


def _version(*, number: int, score: Score, cause: ScoreChangeCause | None) -> SavedScoreVersion:
    return SavedScoreVersion(
        job_id=JobId(uuid4()),
        version=ScoreVersion(number),
        score=score,
        created_at=datetime(2026, 12, 29, tzinfo=UTC),
        cause=cause,
    )


def _score_with_the_voice_as_number_two() -> Score:
    part = score_with_a_tie_into_a_rest().parts[0]
    measure = part.measures[0]
    moved = replace(measure, voices=(replace(measure.voices[0], voice_number=2),))
    return Score(parts=(replace(part, measures=(moved,)),))


def test_a_change_without_cause_or_record_has_an_unknown_author() -> None:
    versions = (
        _version(number=1, score=score_with_a_tie_into_a_rest(), cause=None),
        _version(number=2, score=_score_with_the_voice_as_number_two(), cause=None),
    )

    entries = history_entries(versions=versions, decisions=())

    assert [entry.author for entry in entries] == [Author.UNKNOWN]


def test_a_voice_that_is_gone_is_a_change_too() -> None:
    score = _score_with_the_voice_as_number_two()
    versions = (
        _version(number=1, score=score_with_a_tie_into_a_rest(), cause=None),
        _version(number=2, score=score, cause=ScoreChangeCause.PAGE_RETRY),
    )

    entries = history_entries(versions=versions, decisions=())

    changes = entries[0].changes
    voices = [(change.place.voice_number, len(change.after)) for change in changes]
    assert voices == [(2, 2), (1, 0)]

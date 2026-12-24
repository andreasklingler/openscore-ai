from dataclasses import replace

import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_surveys import (
    SurveyAlreadyStoredError,
    SurveyRecord,
)
from app.storage.repositories.stored_survey_repository import (
    StoredSurveyRepository,
    survey_key_text,
)
from tests.support.sample_surveys import sample_survey_key, sample_survey_record


@pytest.fixture
def repository(session: Session) -> StoredSurveyRepository:
    return StoredSurveyRepository(session=session)


def test_unknown_key_finds_nothing(repository: StoredSurveyRepository) -> None:
    assert repository.find_survey(sample_survey_key()) is None


@pytest.mark.parametrize(
    "record",
    [
        sample_survey_record(),
        replace(
            sample_survey_record(),
            cache_key=replace(sample_survey_key(), temperature=0.5, reasoning_effort=None),
            call_duration_seconds=None,
        ),
    ],
)
def test_saved_record_reads_back_equal_after_commit(session: Session, record: SurveyRecord) -> None:
    repository = StoredSurveyRepository(session=session)
    repository.save_survey(record)
    session.commit()
    session.expire_all()

    assert repository.find_survey(record.cache_key) == record


@pytest.mark.parametrize(
    ("field_name", "other_value"),
    [
        ("image_hash", ContentHash(sha256_hex="d" * 64)),
        ("provider", "other-provider"),
        ("model", "gpt-other"),
        ("temperature", 0.5),
        ("prompt_version", "survey/v2"),
        ("schema_version", 2),
        ("reasoning_effort", "high"),
        ("reasoning_effort", None),
    ],
)
def test_any_changed_key_part_misses_the_stored_record(
    repository: StoredSurveyRepository, field_name: str, other_value: object
) -> None:
    repository.save_survey(sample_survey_record())
    other_key = replace(sample_survey_key(), **{field_name: other_value})

    assert repository.find_survey(other_key) is None


def test_second_save_under_the_same_key_is_rejected(repository: StoredSurveyRepository) -> None:
    record = sample_survey_record()
    repository.save_survey(record)

    with pytest.raises(SurveyAlreadyStoredError):
        repository.save_survey(replace(record, input_tokens=1))


def test_whole_number_temperature_gives_the_same_key_text() -> None:
    whole_number_key = replace(sample_survey_key(), temperature=0)
    float_key = replace(sample_survey_key(), temperature=0.0)

    assert survey_key_text(whole_number_key) == survey_key_text(float_key)


def test_key_text_is_pinned() -> None:
    # The text is the primary key of stored rows: changing it would orphan every stored answer.
    expected_text = (
        '{"image_sha256":"' + "c" * 64 + '","model":"gpt-test","prompt_version":"survey/v1",'
        '"provider":"openai","reasoning_effort":"low","schema_version":1,"temperature":null}'
    )

    assert survey_key_text(sample_survey_key()) == expected_text

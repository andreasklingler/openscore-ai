from dataclasses import replace

import pytest
from sqlalchemy.orm import Session

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_transcriptions import (
    TranscriptionAlreadyStoredError,
)
from app.storage.engine.database import (
    create_database_engine,
    create_session_factory,
)
from app.storage.repositories.stored_transcription_repository import (
    StoredTranscriptionRepository,
    cache_key_text,
)
from tests.support.sample_transcriptions import sample_cache_key, sample_record

LAYOUT_HINT_HASH = ContentHash(sha256_hex="d" * 64)


@pytest.fixture
def repository(session: Session) -> StoredTranscriptionRepository:
    return StoredTranscriptionRepository(session=session)


def test_unknown_key_finds_nothing(repository: StoredTranscriptionRepository) -> None:
    assert repository.find_transcription(sample_cache_key()) is None


def test_saved_record_reads_back_equal_after_commit(
    session: Session, repository: StoredTranscriptionRepository
) -> None:
    record = sample_record(cache_key=sample_cache_key())
    repository.save_transcription(record)
    session.commit()
    session.expire_all()

    found_record = repository.find_transcription(sample_cache_key())

    assert found_record == record


def test_record_with_temperature_left_out_reads_back_equal(
    session: Session, repository: StoredTranscriptionRepository
) -> None:
    cache_key = sample_cache_key(temperature=None)
    record = sample_record(cache_key=cache_key)
    repository.save_transcription(record)
    session.commit()

    assert repository.find_transcription(cache_key) == record


@pytest.mark.parametrize(
    ("field_name", "other_value"),
    [
        ("image_hash", ContentHash(sha256_hex="d" * 64)),
        ("provider", "other-provider"),
        ("model", "gpt-other"),
        ("temperature", 0.5),
        ("temperature", None),
        ("prompt_version", "transcription/v2"),
        ("schema_version", 2),
    ],
)
def test_any_changed_key_part_misses_the_stored_record(
    repository: StoredTranscriptionRepository, field_name: str, other_value: object
) -> None:
    repository.save_transcription(sample_record(cache_key=sample_cache_key()))
    other_key = replace(sample_cache_key(), **{field_name: other_value})

    assert repository.find_transcription(other_key) is None


def test_second_save_under_the_same_key_is_rejected(
    repository: StoredTranscriptionRepository,
) -> None:
    record = sample_record(cache_key=sample_cache_key())
    repository.save_transcription(record)

    with pytest.raises(TranscriptionAlreadyStoredError):
        repository.save_transcription(replace(record, input_tokens=1))


def test_save_racing_another_session_is_rejected(database_url: str) -> None:
    engine = create_database_engine(database_url)
    try:
        session_factory = create_session_factory(engine)
        record = sample_record(cache_key=sample_cache_key())
        with session_factory() as first_session, session_factory() as second_session:
            # Both sessions look the key up and miss; the first one to save wins.
            second_repository = StoredTranscriptionRepository(session=second_session)
            assert second_repository.find_transcription(sample_cache_key()) is None
            StoredTranscriptionRepository(session=first_session).save_transcription(record)
            first_session.commit()

            with pytest.raises(TranscriptionAlreadyStoredError):
                second_repository.save_transcription(record)
    finally:
        engine.dispose()


def test_whole_number_temperature_gives_the_same_key_text() -> None:
    whole_number_key = sample_cache_key(temperature=0)
    float_key = sample_cache_key(temperature=0.0)

    assert cache_key_text(whole_number_key) == cache_key_text(float_key)


def test_key_text_is_pinned() -> None:
    # The text is the primary key of stored rows: changing it would orphan every stored answer.
    expected_text = (
        '{"image_sha256":"' + "c" * 64 + '","model":"gpt-test","prompt_version":'
        '"transcription/v1","provider":"openai","schema_version":1,"temperature":0.0}'
    )

    assert cache_key_text(sample_cache_key()) == expected_text


def test_key_text_names_the_reasoning_effort_only_when_sent() -> None:
    key_without_effort = sample_cache_key()
    key_with_effort = replace(key_without_effort, reasoning_effort="low")

    assert "reasoning_effort" not in cache_key_text(key_without_effort)
    assert '"reasoning_effort":"low"' in cache_key_text(key_with_effort)


def test_record_with_reasoning_effort_reads_back_equal(
    session: Session, repository: StoredTranscriptionRepository
) -> None:
    cache_key = replace(sample_cache_key(), reasoning_effort="low")
    record = sample_record(cache_key=cache_key)
    repository.save_transcription(record)
    session.commit()
    session.expire_all()

    assert repository.find_transcription(cache_key) == record


def test_another_reasoning_effort_misses_the_stored_record(
    repository: StoredTranscriptionRepository,
) -> None:
    repository.save_transcription(sample_record(cache_key=sample_cache_key()))
    key_with_effort = replace(sample_cache_key(), reasoning_effort="low")

    assert repository.find_transcription(key_with_effort) is None


def test_key_text_names_the_layout_hint_only_when_sent() -> None:
    key_without_hint = sample_cache_key()
    key_with_hint = replace(key_without_hint, layout_hint_hash=LAYOUT_HINT_HASH)

    assert "layout_hint" not in cache_key_text(key_without_hint)
    assert f'"layout_hint_sha256":"{LAYOUT_HINT_HASH.sha256_hex}"' in cache_key_text(key_with_hint)


def test_record_with_layout_hint_reads_back_equal(
    session: Session, repository: StoredTranscriptionRepository
) -> None:
    cache_key = replace(sample_cache_key(), layout_hint_hash=LAYOUT_HINT_HASH)
    record = sample_record(cache_key=cache_key)
    repository.save_transcription(record)
    session.commit()
    session.expire_all()

    assert repository.find_transcription(cache_key) == record


def test_another_layout_hint_misses_the_stored_record(
    repository: StoredTranscriptionRepository,
) -> None:
    key_with_hint = replace(sample_cache_key(), layout_hint_hash=LAYOUT_HINT_HASH)
    repository.save_transcription(sample_record(cache_key=key_with_hint))
    other_hint_hash = ContentHash(sha256_hex="e" * 64)

    assert repository.find_transcription(sample_cache_key()) is None
    assert (
        repository.find_transcription(replace(key_with_hint, layout_hint_hash=other_hint_hash))
        is None
    )


def test_record_with_call_duration_reads_back_equal(
    session: Session, repository: StoredTranscriptionRepository
) -> None:
    record = replace(sample_record(cache_key=sample_cache_key()), call_duration_seconds=42.5)
    repository.save_transcription(record)
    session.commit()
    session.expire_all()

    assert repository.find_transcription(sample_cache_key()) == record

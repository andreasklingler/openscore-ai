from dataclasses import replace
from datetime import datetime

import pytest

from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.support.sample_transcriptions import sample_cache_key, sample_record


@pytest.mark.parametrize("field_name", ["provider", "model", "prompt_version"])
def test_cache_key_rejects_an_empty_name(field_name: str) -> None:
    with pytest.raises(InvalidDomainValueError, match=field_name):
        replace(sample_cache_key(), **{field_name: ""})


def test_cache_key_rejects_schema_version_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="schema_version"):
        replace(sample_cache_key(), schema_version=0)


def test_cache_key_allows_a_temperature_left_out_of_the_call() -> None:
    cache_key = sample_cache_key(temperature=None)

    assert cache_key.temperature is None


def test_record_rejects_a_time_without_time_zone() -> None:
    record = sample_record(cache_key=sample_cache_key())

    with pytest.raises(InvalidDomainValueError, match="time zone"):
        replace(record, called_at=datetime(2026, 12, 20, 21, 30))


@pytest.mark.parametrize("field_name", ["input_tokens", "output_tokens"])
def test_record_rejects_negative_tokens(field_name: str) -> None:
    record = sample_record(cache_key=sample_cache_key())

    with pytest.raises(InvalidDomainValueError, match=field_name):
        replace(record, **{field_name: -1})


def test_record_repr_leaves_out_the_output() -> None:
    record = sample_record(cache_key=sample_cache_key())

    assert "measures" not in repr(record)


def test_record_rejects_a_negative_call_duration() -> None:
    record = sample_record(cache_key=sample_cache_key())

    with pytest.raises(InvalidDomainValueError, match="call_duration_seconds"):
        replace(record, call_duration_seconds=-0.5)


def test_record_allows_an_unknown_call_duration() -> None:
    record = sample_record(cache_key=sample_cache_key())

    assert record.call_duration_seconds is None

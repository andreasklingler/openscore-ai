from dataclasses import replace
from datetime import datetime

import pytest

from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.support.sample_surveys import sample_survey_key, sample_survey_record


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [("provider", ""), ("model", ""), ("prompt_version", ""), ("schema_version", 0)],
)
def test_key_rejects_empty_names_and_schema_version_zero(
    field_name: str, invalid_value: object
) -> None:
    with pytest.raises(InvalidDomainValueError, match=field_name):
        replace(sample_survey_key(), **{field_name: invalid_value})


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        ("called_at", datetime(2026, 12, 21, 21, 30)),
        ("input_tokens", -1),
        ("output_tokens", -1),
        ("call_duration_seconds", -0.5),
    ],
)
def test_record_rejects_naive_times_and_negative_numbers(
    field_name: str, invalid_value: object
) -> None:
    with pytest.raises(InvalidDomainValueError, match=field_name):
        replace(sample_survey_record(), **{field_name: invalid_value})


def test_record_repr_leaves_out_the_sheet_contents() -> None:
    assert "soprano" not in repr(sample_survey_record())

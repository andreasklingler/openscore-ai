from datetime import UTC, datetime

import pytest

from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    LlmProvider,
    PromptVersion,
)


def provenance_at(timestamp: datetime) -> LlmCallProvenance:
    return LlmCallProvenance(
        provider=LlmProvider.OPENAI,
        model="gpt-test",
        prompt_version=PromptVersion("transcription/v1"),
        timestamp=timestamp,
        input_tokens=1200,
        output_tokens=300,
    )


def test_provenance_keeps_a_timestamp_with_time_zone() -> None:
    timestamp = datetime(2026, 12, 20, 21, 0, tzinfo=UTC)

    provenance = provenance_at(timestamp)

    assert provenance.timestamp == timestamp


def test_provenance_rejects_a_timestamp_without_time_zone() -> None:
    naive_timestamp = datetime(2026, 12, 20, 21, 0)

    with pytest.raises(ValueError, match="time zone"):
        provenance_at(naive_timestamp)

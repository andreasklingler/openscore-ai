import pytest

from app.llm.client import LlmTokenUsage


def test_token_usage_keeps_input_and_output_tokens() -> None:
    usage = LlmTokenUsage(input_tokens=1200, output_tokens=300)

    assert usage.input_tokens == 1200
    assert usage.output_tokens == 300


def test_token_usage_rejects_negative_input_tokens() -> None:
    with pytest.raises(ValueError, match="negative"):
        LlmTokenUsage(input_tokens=-1, output_tokens=0)


def test_token_usage_rejects_negative_output_tokens() -> None:
    with pytest.raises(ValueError, match="negative"):
        LlmTokenUsage(input_tokens=0, output_tokens=-1)

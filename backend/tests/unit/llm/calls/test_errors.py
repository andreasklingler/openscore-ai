from app.llm.calls.client import LlmTokenUsage
from app.llm.calls.errors import (
    TransientLlmError,
)


def test_llm_call_error_carries_usage_of_failed_attempt() -> None:
    usage = LlmTokenUsage(input_tokens=1200, output_tokens=0)

    error = TransientLlmError(message="Timed out.", usage=usage)

    assert error.usage == usage
    assert error.message == "Timed out."

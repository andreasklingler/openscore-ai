import pytest

from app.llm.calls.output_model import (
    printed_text_or_none,
)


@pytest.mark.parametrize(
    ("text", "expected_text"),
    [(" Kyrie ", "Kyrie"), ("   ", None), ("", None), (None, None)],
)
def test_printed_text_is_stripped_and_blank_text_is_none(
    text: str | None, expected_text: str | None
) -> None:
    assert printed_text_or_none(text) == expected_text

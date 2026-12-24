import pytest

from app.llm.calls.client import (
    PromptVersion,
)
from app.llm.calls.prompt_files import (
    load_prompt_instructions,
)


def test_transcription_prompt_v1_is_loaded() -> None:
    instructions = load_prompt_instructions(prompt_version=PromptVersion("transcription/v1"))

    assert instructions.startswith("You transcribe one page of handwritten sheet music")


def test_unknown_prompt_version_is_a_programming_error() -> None:
    with pytest.raises(FileNotFoundError):
        load_prompt_instructions(prompt_version=PromptVersion("transcription/v0"))

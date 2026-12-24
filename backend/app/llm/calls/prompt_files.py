"""Versioned prompt files (docs/conventions.md, section 6).

A prompt lives in `app/llm/prompts/<stage>/<version>.md` and is never changed once used:
changing a prompt means a new file and a new version, because the version is part of the key of
stored results.
"""

from functools import cache
from pathlib import Path

from app.llm.calls.client import (
    PromptVersion,
)

PROMPTS_DIRECTORY = Path(__file__).parents[1] / "prompts"
PROMPT_FILE_SUFFIX = ".md"


@cache
def load_prompt_instructions(*, prompt_version: PromptVersion) -> str:
    """Read the instructions of a prompt version, for example `transcription/v1`.

    The file is read once per process; prompt files never change while the process runs.

    Raises:
        FileNotFoundError: No prompt file exists for this version (a programming error).
    """
    prompt_file = PROMPTS_DIRECTORY / f"{prompt_version}{PROMPT_FILE_SUFFIX}"
    return prompt_file.read_text(encoding="utf-8")

"""The reading choice in the prompt: who is on which staff, and which staves not to read.

The rules for using the list are in the prompt file `transcription/choice-v1`; this module only
adds the user's staves. See "Prompt" in docs/spec/modules/transcription.md. Pure apart from
loading the prompt file.
"""

import json

from app.domain.sheet.reading_choice import (
    ReadingChoice,
    ReadingStaffChoice,
)
from app.llm.calls.client import (
    PromptVersion,
)
from app.llm.calls.prompt_files import (
    load_prompt_instructions,
)

READING_CHOICE_PROMPT_VERSION = PromptVersion("transcription/choice-v1")
"""The rules added to the reading prompt when the user checked the sheet first."""


def reading_choice_hint(*, reading_choice: ReadingChoice) -> str:
    """Write the rules of the prompt file, followed by one line per staff of the choice."""
    rules = load_prompt_instructions(prompt_version=READING_CHOICE_PROMPT_VERSION)
    staff_lines = [_staff_line(staff) for staff in reading_choice.staves]
    return "\n".join([rules, *staff_lines])


def _staff_line(staff: ReadingStaffChoice) -> str:
    """Write one staff, for example `- Staff 1: "Soprano" and "Alto"`."""
    # Quoted as JSON strings, so a name with a line break or a quote stays one name.
    names = " and ".join(
        json.dumps(performer.name, ensure_ascii=False) for performer in staff.performers
    )
    skip_note = ", do not read" if staff.is_skipped else ""
    return f"- Staff {staff.staff_number}: {names}{skip_note}"

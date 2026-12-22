"""An `LlmClient` for tests that answers from a script instead of calling a provider."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.llm.client import LlmProvider, LlmRequest, LlmResponse, LlmTokenUsage
from app.llm.errors import LlmCallError
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_one_note_voiced_page,
    sample_voiced_page_output,
)

SCRIPTED_USAGE = LlmTokenUsage(input_tokens=100, output_tokens=50)
SCRIPTED_TOKENS_PER_CALL = SCRIPTED_USAGE.input_tokens + SCRIPTED_USAGE.output_tokens

type ScriptedOutcome = LlmResponse | LlmCallError


def one_note_page_response() -> LlmResponse:
    """A valid answer: one measure with one note."""
    return LlmResponse(output_text=json.dumps(sample_one_note_voiced_page()), usage=SCRIPTED_USAGE)


def empty_page_response() -> LlmResponse:
    """A valid answer for a page without music: no measures."""
    return LlmResponse(
        output_text=json.dumps(sample_voiced_page_output(measures=[])), usage=SCRIPTED_USAGE
    )


@dataclass(kw_only=True)
class ScriptedLlmClient:
    """Answers each call with the next scripted outcome; after the script, with `then`."""

    outcomes: Sequence[ScriptedOutcome] = ()
    then: ScriptedOutcome = field(default_factory=one_note_page_response)
    requests: list[LlmRequest] = field(default_factory=list[LlmRequest])

    @property
    def provider(self) -> LlmProvider:
        return LlmProvider.OPENAI

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        call_index = len(self.requests)
        self.requests.append(request)
        outcome = self.outcomes[call_index] if call_index < len(self.outcomes) else self.then
        if isinstance(outcome, LlmCallError):
            raise outcome
        return outcome

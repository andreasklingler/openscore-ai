"""An `LlmClient` for tests that answers from a script instead of calling a provider."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.llm.client import LlmProvider, LlmRequest, LlmResponse, LlmTokenUsage
from app.llm.errors import LlmCallError
from app.llm.survey.output_schema import SURVEY_SCHEMA_NAME
from tests.unit.llm.survey.sample_outputs import sample_survey_output
from tests.unit.llm.transcription.sample_voiced_outputs import (
    as_marked_output,
    sample_one_note_voiced_page,
    sample_voiced_page_output,
)

SCRIPTED_USAGE = LlmTokenUsage(input_tokens=100, output_tokens=50)
SCRIPTED_TOKENS_PER_CALL = SCRIPTED_USAGE.input_tokens + SCRIPTED_USAGE.output_tokens

type ScriptedOutcome = LlmResponse | LlmCallError


def one_note_page_response() -> LlmResponse:
    """A valid answer: one measure with one note."""
    return LlmResponse(
        output_text=json.dumps(as_marked_output(sample_one_note_voiced_page())),
        usage=SCRIPTED_USAGE,
    )


def empty_page_response() -> LlmResponse:
    """A valid answer for a page without music: no measures."""
    page_output = as_marked_output(sample_voiced_page_output(measures=[]))
    return LlmResponse(output_text=json.dumps(page_output), usage=SCRIPTED_USAGE)


def empty_survey_response() -> LlmResponse:
    """A valid survey of a page without staves, which costs no tokens."""
    survey_output = sample_survey_output(staves=[])
    no_tokens = LlmTokenUsage(input_tokens=0, output_tokens=0)
    return LlmResponse(output_text=json.dumps(survey_output), usage=no_tokens)


@dataclass(kw_only=True)
class ScriptedLlmClient:
    """Answers each call with the next scripted outcome; after the script, with `then`."""

    outcomes: Sequence[ScriptedOutcome] = ()
    then: ScriptedOutcome = field(default_factory=one_note_page_response)
    requests: list[LlmRequest] = field(default_factory=list[LlmRequest])
    # The worker's survey call is answered and recorded apart from the script, so a script
    # still describes the page readings only. Tests of the survey itself turn this off.
    answers_surveys_apart: bool = True
    survey_outcome: ScriptedOutcome = field(default_factory=empty_survey_response)
    survey_requests: list[LlmRequest] = field(default_factory=list[LlmRequest])

    @property
    def provider(self) -> LlmProvider:
        return LlmProvider.OPENAI

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        if self.answers_surveys_apart and request.output_schema_name == SURVEY_SCHEMA_NAME:
            self.survey_requests.append(request)
            outcome = self.survey_outcome
        else:
            call_index = len(self.requests)
            self.requests.append(request)
            outcome = self.outcomes[call_index] if call_index < len(self.outcomes) else self.then
        if isinstance(outcome, LlmCallError):
            raise outcome
        return outcome

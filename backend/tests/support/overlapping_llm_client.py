"""An `LlmClient` for tests of parallel page reading, whose calls overlap when they can."""

import asyncio
from dataclasses import dataclass, field

from app.llm.calls.client import (
    LlmProvider,
    LlmRequest,
    LlmResponse,
)
from tests.support.scripted_llm_client import one_note_page_response

EVENT_LOOP_ROUNDS_PER_CALL = 5
"""Enough rounds for every page that may start to start before a running call ends."""


@dataclass(kw_only=True)
class OverlappingLlmClient:
    """Answers every call with one note, letting other calls start first, and counts them."""

    requests: list[LlmRequest] = field(default_factory=list[LlmRequest])
    running_calls: int = 0
    most_calls_at_once: int = 0

    @property
    def provider(self) -> LlmProvider:
        return LlmProvider.OPENAI

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        self.running_calls += 1
        self.most_calls_at_once = max(self.most_calls_at_once, self.running_calls)
        for _ in range(EVENT_LOOP_ROUNDS_PER_CALL):
            await asyncio.sleep(0)
        self.running_calls -= 1
        return one_note_page_response()

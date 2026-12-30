"""An `LlmClient` that asks for every answer at the cheaper, delayed price."""

from dataclasses import dataclass, replace

from app.llm.calls.client import CompletionWindow, LlmClient, LlmProvider, LlmRequest, LlmResponse


@dataclass(frozen=True, slots=True, kw_only=True)
class DelayedLlmClient:
    """Passes each request on with a completion window.

    Attributes:
        client: The client that sends the requests.
        completion_window: How long the provider may take.
    """

    client: LlmClient
    completion_window: CompletionWindow

    @property
    def provider(self) -> LlmProvider:
        """The provider the wrapped client calls."""
        return self.client.provider

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        """Send the request once, to be answered within the completion window."""
        delayed_request = replace(request, completion_window=self.completion_window)
        return await self.client.complete(request=delayed_request)

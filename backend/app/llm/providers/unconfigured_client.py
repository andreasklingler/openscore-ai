"""The client the worker uses while no API key is configured.

Without a key the worker still runs: it prepares pages and reuses stored AI results. Every page
that would need a new call fails with `request_rejected`, which is what the provider answers to
a missing key, and can be retried once a key is set.
"""

import logging

from app.core.config import (
    AppSettings,
)
from app.llm.calls.client import (
    NO_TOKENS_USED,
    LlmClient,
    LlmProvider,
    LlmRequest,
    LlmResponse,
)
from app.llm.calls.errors import (
    LlmNotConfiguredError,
    LlmRequestRejectedError,
)
from app.llm.providers.openai_provider import (
    create_openai_llm_client,
)

logger = logging.getLogger(__name__)


class UnconfiguredLlmClient:
    """An `LlmClient` that rejects every request because no API key is configured.

    It stands in for the OpenAI client, so stored results of OpenAI calls are still found.
    """

    @property
    def provider(self) -> LlmProvider:
        """The provider whose key is missing: OpenAI."""
        return LlmProvider.OPENAI

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        """Reject the request without calling anyone.

        Raises:
            LlmRequestRejectedError: Always; no tokens were used.
        """
        del request  # required by the protocol; nothing is sent
        raise LlmRequestRejectedError(
            message="No OpenAI API key is configured.", usage=NO_TOKENS_USED
        )


def create_llm_client_or_stand_in(*, settings: AppSettings) -> LlmClient:
    """Create the OpenAI client, or the stand-in that rejects every call if no key is set.

    The worker uses this, so a missing key fails pages that need a new call instead of
    stopping the worker. A warning at start says why.
    """
    try:
        return create_openai_llm_client(settings=settings)
    except LlmNotConfiguredError:
        logger.warning(
            "No OpenAI API key is configured (OPENSCORE_OPENAI_API_KEY); pages that need a "
            "new AI call fail with request_rejected until one is set"
        )
        return UnconfiguredLlmClient()

"""The OpenAI provider: the only module that imports the OpenAI SDK.

It sends one request to the Responses API with strict structured output and maps every outcome
to an `LlmResponse` or an `LlmCallError` subclass. The SDK's own retries are turned off, because
`app.llm.calls.stage_call` owns the retry loop and the budget check before each attempt.
"""

import base64
import json
import logging
import time
from dataclasses import dataclass
from typing import Literal, assert_never, override

from openai import APIConnectionError, APIError, APIStatusError, AsyncOpenAI, Omit, omit
from openai.types.responses import (
    Response,
    ResponseFormatTextJSONSchemaConfigParam,
    ResponseInputParam,
    ResponseTextConfigParam,
)
from openai.types.responses.response_create_params import BackgroundOptions
from openai.types.shared_params import Reasoning

from app.core.config import AppSettings
from app.llm.calls.client import (
    NO_TOKENS_USED,
    CompletionWindow,
    LlmImage,
    LlmProvider,
    LlmRequest,
    LlmResponse,
    LlmTokenUsage,
    ReasoningEffort,
)
from app.llm.calls.errors import (
    LlmCallError,
    LlmNotConfiguredError,
    TransientLlmError,
)
from app.llm.providers.openai_answers import (
    finished_response,
    llm_error_from_status_error,
    llm_response_from_api_response,
)

logger = logging.getLogger(__name__)

NO_SDK_RETRIES = 0
SUCCESS_OUTCOME = "success"


@dataclass(frozen=True, slots=True, kw_only=True)
class _FinishedCall:
    """What is logged about one attempt, successful or not."""

    request: LlmRequest
    usage: LlmTokenUsage
    outcome: str
    duration_seconds: float


class OpenAiLlmClient:
    """`LlmClient` for OpenAI's Responses API.

    The wrapped SDK client holds an HTTP connection pool. Create one per process and let it
    live as long as the process (the worker).
    """

    def __init__(self, *, sdk_client: AsyncOpenAI) -> None:
        """Wrap an SDK client. Use `create_openai_llm_client` outside tests."""
        self._sdk_client = sdk_client

    @property
    def provider(self) -> LlmProvider:
        """The provider this client calls: always OpenAI."""
        return LlmProvider.OPENAI

    async def complete(self, *, request: LlmRequest) -> LlmResponse:
        """Send the request once and return the raw JSON output with its token usage.

        With a completion window the call waits for the delayed answer, which can take hours.

        Raises:
            TransientLlmError: Timeout, connection error, server error or rate limit.
            LlmRefusalError: The model refused or the content filter stopped the output.
            LlmRequestRejectedError: The provider rejected the request.
            LlmOutputTruncatedError: The output hit `max_output_tokens`.
        """
        started_at = time.monotonic()
        try:
            sent_response = await self._send_request(request=request)
            api_response = await finished_response(
                sdk_client=self._sdk_client, response=sent_response
            )
            llm_response = llm_response_from_api_response(api_response=api_response)
        except LlmCallError as error:
            self._log_call(
                call=_FinishedCall(
                    request=request,
                    usage=error.usage,
                    outcome=type(error).__name__,
                    duration_seconds=time.monotonic() - started_at,
                )
            )
            raise
        self._log_call(
            call=_FinishedCall(
                request=request,
                usage=llm_response.usage,
                outcome=SUCCESS_OUTCOME,
                duration_seconds=time.monotonic() - started_at,
            )
        )
        return llm_response

    async def _send_request(self, *, request: LlmRequest) -> Response:
        """Call the Responses API and turn SDK exceptions into our error types."""
        # A temperature of None is not sent at all; the SDK would send it as null.
        temperature = omit if request.temperature is None else request.temperature
        reasoning = api_reasoning_from_request(request=request)
        window = request.completion_window
        is_delayed = window is not None
        try:
            return await self._sdk_client.responses.create(
                model=request.model,
                instructions=request.instructions,
                input=api_input_from_request(request=request),
                text=api_text_config_from_request(request=request),
                temperature=temperature,
                reasoning=reasoning,
                max_output_tokens=request.max_output_tokens,
                timeout=request.timeout_seconds,
                # OpenAI keeps a background answer only for a short while when nothing is
                # stored, so it may be gone after a long sleep of the PC. Storing would keep
                # the sheet's picture at OpenAI for weeks: not done without the user's yes.
                store=False,
                background=True if is_delayed else omit,
                background_options=api_background_options_from_window(window=window),
                # The lower price only holds for standard processing.
                service_tier="default" if is_delayed else omit,
            )
        except APIConnectionError as error:
            # Includes APITimeoutError. Nothing was charged.
            raise TransientLlmError(
                message="Could not reach OpenAI or the call timed out.", usage=NO_TOKENS_USED
            ) from error
        except APIStatusError as error:
            raise llm_error_from_status_error(error=error) from error
        except (APIError, json.JSONDecodeError) as error:
            # An answer the SDK could not parse (it raises JSONDecodeError for a body that is not
            # JSON). Keeps the protocol's promise that only LlmCallError subclasses leave
            # `complete`.
            raise TransientLlmError(
                message="OpenAI sent an answer the SDK could not read.", usage=NO_TOKENS_USED
            ) from error

    def _log_call(self, *, call: _FinishedCall) -> None:
        """Log provider, model, prompt version, tokens, outcome and duration.

        Never the prompt, the image or the output.
        """
        logger.info(
            "LLM call provider=%s model=%s prompt_version=%s input_tokens=%d output_tokens=%d "
            "outcome=%s duration_seconds=%.1f",
            self.provider,
            call.request.model,
            call.request.prompt_version,
            call.usage.input_tokens,
            call.usage.output_tokens,
            call.outcome,
            call.duration_seconds,
        )

    @override
    def __repr__(self) -> str:
        """Show the provider only, so the API key never ends up in a log."""
        return f"OpenAiLlmClient(provider={self.provider})"


def create_openai_llm_client(*, settings: AppSettings) -> OpenAiLlmClient:
    """Create the OpenAI client from config.

    Raises:
        LlmNotConfiguredError: No OpenAI API key is configured.
    """
    if settings.openai_api_key is None:
        raise LlmNotConfiguredError(message="No OpenAI API key is configured.")
    sdk_client = AsyncOpenAI(
        api_key=settings.openai_api_key.get_secret_value(),
        max_retries=NO_SDK_RETRIES,
    )
    return OpenAiLlmClient(sdk_client=sdk_client)


def api_input_from_request(*, request: LlmRequest) -> ResponseInputParam:
    """Build the user input: the image, followed by the request's text if it has any."""
    image_input = api_input_from_image(page_image=request.page_image)
    if request.input_text is None:
        return image_input
    text_input: ResponseInputParam = [{"role": "user", "content": request.input_text}]
    return [*image_input, *text_input]


def api_input_from_image(*, page_image: LlmImage) -> ResponseInputParam:
    """Build the user input: the image as a base64 data URL, in the detail it asks for."""
    encoded_image = base64.b64encode(page_image.data).decode("ascii")
    image_data_url = f"data:{page_image.media_type};base64,{encoded_image}"
    return [
        {
            "role": "user",
            "content": [
                {
                    "type": "input_image",
                    "image_url": image_data_url,
                    "detail": page_image.detail.value,
                }
            ],
        }
    ]


def api_reasoning_from_request(*, request: LlmRequest) -> Reasoning | Omit:
    """Send the requested reasoning effort, or nothing so that the model's default applies."""
    if request.reasoning_effort is None:
        return omit
    return {"effort": api_effort_from_reasoning_effort(reasoning_effort=request.reasoning_effort)}


def api_effort_from_reasoning_effort(
    *,
    reasoning_effort: ReasoningEffort,
) -> Literal["none", "minimal", "low", "medium", "high"]:
    """Name the effort the way the Responses API spells it."""
    match reasoning_effort:
        case ReasoningEffort.NONE:
            return "none"
        case ReasoningEffort.MINIMAL:
            return "minimal"
        case ReasoningEffort.LOW:
            return "low"
        case ReasoningEffort.MEDIUM:
            return "medium"
        case ReasoningEffort.HIGH:
            return "high"


def api_background_options_from_window(
    *, window: CompletionWindow | None
) -> BackgroundOptions | Omit:
    """Say how long a delayed answer may take; nothing for an immediate one."""
    match window:
        case None:
            return omit
        case CompletionWindow.TWO_HOURS:
            return {"completion_window": "2h"}
        case CompletionWindow.EIGHT_HOURS:
            return {"completion_window": "8h"}
        case _:
            assert_never(window)


def api_text_config_from_request(*, request: LlmRequest) -> ResponseTextConfigParam:
    """Ask for JSON that strictly follows the request's output schema."""
    output_json_schema: dict[str, object] = dict(request.output_json_schema)
    json_schema_format: ResponseFormatTextJSONSchemaConfigParam = {
        "type": "json_schema",
        "name": request.output_schema_name,
        "schema": output_json_schema,
        "strict": True,
    }
    return {"format": json_schema_format}

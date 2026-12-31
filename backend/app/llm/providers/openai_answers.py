"""What OpenAI answers, in our own terms: errors, finished responses and delayed ones.

A delayed answer (background mode) is asked for until it is there.
"""

import asyncio
import json
import logging
import time
from http import HTTPStatus

from openai import APIError, APIStatusError, AsyncOpenAI
from openai.types.responses import Response

from app.llm.calls.client import NO_TOKENS_USED, LlmResponse, LlmTokenUsage
from app.llm.calls.errors import (
    LlmCallError,
    LlmOutputTruncatedError,
    LlmRefusalError,
    LlmRequestRejectedError,
    TransientLlmError,
)

logger = logging.getLogger(__name__)

# OpenAI answers 429 with this marker when the account's quota or credits are used up: waiting
# won't help. It comes as the error code, or as the error type with a more specific code such
# as "credit_balance_exhausted" (seen on a prepaid account with no credits left).
QUOTA_EXHAUSTED_MARKER = "insufficient_quota"

# A delayed answer is asked for this often, for as long as the longest window and then as long
# again: the provider only aims for the window.
DELAYED_ANSWER_POLL_SECONDS = 60.0
DELAYED_ANSWER_DEADLINE_SECONDS = 2 * 8 * 60 * 60
STATUS_QUESTION_TIMEOUT_SECONDS = 60.0
UNFINISHED_STATUSES = frozenset({"queued", "in_progress"})

# Statuses that may succeed when sent again; every other 4xx means the request itself is wrong.
TRANSIENT_HTTP_STATUSES = frozenset(
    {HTTPStatus.REQUEST_TIMEOUT, HTTPStatus.CONFLICT, HTTPStatus.TOO_MANY_REQUESTS}
)


async def finished_response(*, sdk_client: AsyncOpenAI, response: Response) -> Response:
    """Ask again until a delayed answer is there; an immediate one already is."""
    if response.status not in UNFINISHED_STATUSES:
        return response
    # Ids only, so that a paid request can be traced if the process stops meanwhile.
    logger.info("Waiting for the delayed answer %s", response.id)
    deadline = time.monotonic() + DELAYED_ANSWER_DEADLINE_SECONDS
    while response.status in UNFINISHED_STATUSES:
        await asyncio.sleep(DELAYED_ANSWER_POLL_SECONDS)
        response = await _retrieved_response(sdk_client=sdk_client, response=response)
        is_overdue = time.monotonic() > deadline
        if is_overdue and response.status in UNFINISHED_STATUSES:
            await _give_up(sdk_client=sdk_client, response=response)
    return response


async def _retrieved_response(*, sdk_client: AsyncOpenAI, response: Response) -> Response:
    """The delayed answer as it is now; unchanged while OpenAI cannot be asked.

    A failed question must not fail the call, which would send and pay for it anew: a PC
    that just woke up may have no network yet.
    """
    try:
        return await sdk_client.responses.retrieve(
            response.id, timeout=STATUS_QUESTION_TIMEOUT_SECONDS
        )
    except APIStatusError as error:
        if error.status_code == HTTPStatus.NOT_FOUND:
            raise TransientLlmError(
                message="The delayed answer is no longer kept.", usage=NO_TOKENS_USED
            ) from error
        status_error = llm_error_from_status_error(error=error)
        if isinstance(status_error, TransientLlmError):
            return response
        raise status_error from error
    except (APIError, json.JSONDecodeError):
        # No connection, a timeout or an answer that cannot be read.
        return response


async def _give_up(*, sdk_client: AsyncOpenAI, response: Response) -> None:
    """Cancel an overdue request, so that it is not paid for beside the one sent next.

    Raises:
        TransientLlmError: Always.
    """
    try:
        await sdk_client.responses.cancel(response.id, timeout=STATUS_QUESTION_TIMEOUT_SECONDS)
    except (APIError, json.JSONDecodeError):
        logger.warning("The overdue answer %s could not be cancelled", response.id)
    raise TransientLlmError(
        message="The delayed answer did not arrive in time.", usage=NO_TOKENS_USED
    )


def llm_error_from_status_error(*, error: APIStatusError) -> LlmCallError:
    """Map an HTTP error answer to a transient or a rejected-request error. Nothing was charged."""
    status_code = error.status_code
    is_server_error = status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
    is_quota_exhausted_code = error.code == QUOTA_EXHAUSTED_MARKER
    is_quota_exhausted_type = error.type == QUOTA_EXHAUSTED_MARKER
    is_quota_exhausted = is_quota_exhausted_code or is_quota_exhausted_type
    if is_quota_exhausted:
        return LlmRequestRejectedError(
            message="The OpenAI account's quota is used up.", usage=NO_TOKENS_USED
        )
    if is_server_error or status_code in TRANSIENT_HTTP_STATUSES:
        return TransientLlmError(
            message=f"OpenAI answered HTTP {status_code}; the call may succeed later.",
            usage=NO_TOKENS_USED,
        )
    return LlmRequestRejectedError(
        message=f"OpenAI rejected the request with HTTP {status_code}.",
        usage=NO_TOKENS_USED,
    )


def token_usage_from_api_response(*, api_response: Response) -> LlmTokenUsage:
    """Read the tokens the response used; zero when OpenAI reports none."""
    if api_response.usage is None:
        return NO_TOKENS_USED
    return LlmTokenUsage(
        input_tokens=api_response.usage.input_tokens,
        output_tokens=api_response.usage.output_tokens,
    )


def refusal_text_from_api_response(*, api_response: Response) -> str | None:
    """Return the model's refusal, if the output contains one."""
    for output_item in api_response.output:
        if output_item.type != "message":
            continue
        for content_part in output_item.content:
            if content_part.type == "refusal":
                return content_part.refusal
    return None


def llm_response_from_api_response(*, api_response: Response) -> LlmResponse:
    """Turn a finished API response into an `LlmResponse`, or raise the matching error.

    Raises:
        LlmOutputTruncatedError: The output hit `max_output_tokens`.
        LlmRefusalError: The model refused or the content filter stopped the output.
        TransientLlmError: The response failed on OpenAI's side.
    """
    usage = token_usage_from_api_response(api_response=api_response)
    incomplete_reason = (
        api_response.incomplete_details.reason
        if api_response.incomplete_details is not None
        else None
    )
    if incomplete_reason == "max_output_tokens":
        raise LlmOutputTruncatedError(
            message="The output was cut off at the token limit.", usage=usage
        )
    if incomplete_reason == "content_filter":
        raise LlmRefusalError(message="OpenAI's content filter stopped the output.", usage=usage)
    if refusal_text_from_api_response(api_response=api_response) is not None:
        # The refusal text is not put in the message: it may describe the sheet.
        raise LlmRefusalError(message="The model refused to read the page.", usage=usage)
    if api_response.status != "completed":
        raise TransientLlmError(
            message=f"OpenAI returned status {api_response.status}.", usage=usage
        )
    return LlmResponse(output_text=api_response.output_text, usage=usage)

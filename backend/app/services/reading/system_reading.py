"""Join the results of a page read one system at a time."""

from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.transcription.conversion.system_merge import (
    merged_page_output,
)
from app.llm.transcription.notes.stage import (
    StoredTranscription,
)


def joined_transcription(results: tuple[StoredTranscription, ...]) -> StoredTranscription:
    """Join the results of a page's systems, top system first, into the result of the page."""
    return StoredTranscription(
        output=merged_page_output(tuple(result.output for result in results)),
        schema_version=results[0].schema_version,
        provenance=joined_provenance(tuple(result.provenance for result in results)),
    )


def joined_provenance(calls: tuple[LlmCallProvenance, ...]) -> LlmCallProvenance:
    """Sum the tokens; the calls ran at once, so the longest one is the time they took."""
    durations = [
        call.call_duration_seconds for call in calls if call.call_duration_seconds is not None
    ]
    return LlmCallProvenance(
        provider=calls[0].provider,
        model=calls[0].model,
        prompt_version=calls[0].prompt_version,
        timestamp=max(call.timestamp for call in calls),
        input_tokens=sum(call.input_tokens for call in calls),
        output_tokens=sum(call.output_tokens for call in calls),
        call_duration_seconds=max(durations) if len(durations) == len(calls) else None,
    )

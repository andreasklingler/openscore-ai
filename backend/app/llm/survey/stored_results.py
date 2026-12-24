"""Conversions between the survey stage's answer and the stored `SurveyRecord`.

See "What is stored" in docs/spec/modules/survey.md.
"""

from app.domain.jobs.content_hash import (
    ContentHash,
)
from app.domain.jobs.stored_surveys import (
    SurveyCacheKey,
    SurveyRecord,
)
from app.llm.calls.call_provenance import (
    LlmCallProvenance,
)
from app.llm.calls.client import (
    LlmProvider,
    PromptVersion,
)
from app.llm.calls.errors import (
    StoredResultMismatchError,
)
from app.llm.calls.reasoning_effort import (
    reasoning_effort_name,
)
from app.llm.calls.stage_call import (
    StageAnswer,
)
from app.llm.survey.output_schema import (
    SURVEY_SCHEMA_VERSION,
    SheetSurveyOutput,
)
from app.llm.survey.settings import (
    SurveySettings,
)
from app.llm.survey.stage import (
    SURVEY_PROMPT_VERSION,
    survey_output_from_text,
)


def survey_cache_key(
    *, image_hash: ContentHash, settings: SurveySettings, provider: LlmProvider
) -> SurveyCacheKey:
    """Build the key of surveying this page image now, with the current prompt and schema.

    Args:
        image_hash: The content hash of the page image.
        settings: The model, temperature and reasoning effort the stage will send.
        provider: The provider of the client the stage will call.
    """
    return SurveyCacheKey(
        image_hash=image_hash,
        provider=provider.value,
        model=settings.model,
        temperature=settings.temperature,
        prompt_version=SURVEY_PROMPT_VERSION,
        schema_version=SURVEY_SCHEMA_VERSION,
        reasoning_effort=reasoning_effort_name(reasoning_effort=settings.reasoning_effort),
    )


def survey_record_from_answer(
    *, cache_key: SurveyCacheKey, answer: StageAnswer[SheetSurveyOutput]
) -> SurveyRecord:
    """Turn a new answer into the record that is saved under `cache_key`.

    Args:
        cache_key: The key of the request that was answered.
        answer: The stage's answer to exactly that request.

    Raises:
        StoredResultMismatchError: If another provider, model or prompt version answered.
    """
    _require_answer_matches_key(cache_key=cache_key, answer=answer)
    provenance = answer.provenance
    return SurveyRecord(
        cache_key=cache_key,
        output_json=answer.output.model_dump_json(),
        called_at=provenance.timestamp,
        input_tokens=provenance.input_tokens,
        output_tokens=provenance.output_tokens,
        call_duration_seconds=provenance.call_duration_seconds,
    )


def survey_answer_from_record(*, record: SurveyRecord) -> StageAnswer[SheetSurveyOutput]:
    """Turn a stored record back into the stage's answer, validating the stored output.

    Stored data is boundary data, so the output goes through the same validation as a fresh
    AI answer.

    Raises:
        ValueError: If the stored provider is not one we know.
        InvalidLlmOutputError: If the stored output does not match the survey schema.
    """
    cache_key = record.cache_key
    provenance = LlmCallProvenance(
        provider=LlmProvider(cache_key.provider),
        model=cache_key.model,
        prompt_version=PromptVersion(cache_key.prompt_version),
        timestamp=record.called_at,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        call_duration_seconds=record.call_duration_seconds,
    )
    return StageAnswer(output=survey_output_from_text(record.output_json), provenance=provenance)


def _require_answer_matches_key(
    *, cache_key: SurveyCacheKey, answer: StageAnswer[SheetSurveyOutput]
) -> None:
    """Raise `StoredResultMismatchError` if the answer was not asked for with this key.

    The temperature and reasoning effort are not in the provenance, so they cannot be compared.
    """
    provenance = answer.provenance
    answered_by = (provenance.provider.value, provenance.model, provenance.prompt_version)
    asked_for = (cache_key.provider, cache_key.model, cache_key.prompt_version)
    if answered_by != asked_for:
        message = f"The survey answer by {answered_by} does not match the key for {asked_for}."
        raise StoredResultMismatchError(message)

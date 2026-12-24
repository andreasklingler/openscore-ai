"""The settings the survey stage reads, taken from `AppSettings`."""

from dataclasses import dataclass

from app.core.config import (
    AppSettings,
)
from app.llm.calls.client import (
    ReasoningEffort,
)
from app.llm.calls.reasoning_effort import (
    reasoning_effort_from_setting,
)
from app.llm.calls.stage_call import (
    RetryLimits,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveySettings:
    """Model, parameters and limits of surveying one page.

    Attributes:
        model: The model name sent to the provider.
        temperature: The sampling temperature; None leaves it out of the call, for models that
            reject the parameter.
        reasoning_effort: How long a reasoning model thinks before it answers; None leaves it
            out of the call, so the model's default applies.
        max_output_tokens: The output limit of one attempt, reasoning tokens included.
        timeout_seconds: How long one attempt may take.
        retry_limits: How often to try, and how long to wait in between.
    """

    model: str
    temperature: float | None
    reasoning_effort: ReasoningEffort | None
    max_output_tokens: int
    timeout_seconds: float
    retry_limits: RetryLimits


def survey_settings_from_app_settings(*, settings: AppSettings) -> SurveySettings:
    """Pick the survey settings out of the application settings."""
    return SurveySettings(
        model=settings.survey_model,
        temperature=settings.survey_temperature,
        reasoning_effort=reasoning_effort_from_setting(setting=settings.survey_reasoning_effort),
        max_output_tokens=settings.survey_max_output_tokens,
        timeout_seconds=settings.survey_timeout_seconds,
        retry_limits=RetryLimits(
            max_attempts=settings.survey_max_attempts,
            base_delay_seconds=settings.survey_retry_base_delay_seconds,
        ),
    )

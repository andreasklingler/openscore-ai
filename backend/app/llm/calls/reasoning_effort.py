"""The reasoning effort of a call, as the stages read it from config and store it."""

from app.core.config import (
    ReasoningEffortName,
)
from app.llm.calls.client import (
    ReasoningEffort,
)


def reasoning_effort_from_setting(*, setting: ReasoningEffortName | None) -> ReasoningEffort | None:
    """Turn the configured effort name into the client's effort, keeping "not set" as None."""
    if setting is None:
        return None
    return ReasoningEffort(setting)


def reasoning_effort_name(*, reasoning_effort: ReasoningEffort | None) -> str | None:
    """Name the effort as a cache key stores it, or None when no effort is sent."""
    if reasoning_effort is None:
        return None
    return reasoning_effort.value

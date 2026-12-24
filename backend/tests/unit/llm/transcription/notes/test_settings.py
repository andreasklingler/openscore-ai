import pytest

from app.llm.calls.client import ReasoningEffort
from app.llm.calls.reasoning_effort import reasoning_effort_from_setting


@pytest.mark.parametrize("reasoning_effort", list(ReasoningEffort))
def test_every_effort_name_turns_into_its_client_effort(reasoning_effort: ReasoningEffort) -> None:
    assert reasoning_effort_from_setting(setting=reasoning_effort.value) is reasoning_effort

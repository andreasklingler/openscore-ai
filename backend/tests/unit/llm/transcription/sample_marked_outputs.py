"""AI output with marks (schema version 5) for tests."""

from tests.unit.llm.transcription.sample_outputs import JsonObject
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_voice_output,
    sample_voiced_measure_output,
    sample_voiced_page_output,
)


def sample_marked_voice_output(*, events: list[JsonObject], marks: list[JsonObject]) -> JsonObject:
    """Voice 1 with its events and the marks on them."""
    voice = sample_voice_output(voice_number=1, events=events)
    voice["marks"] = [*marks]
    return voice


def sample_marked_page_output(
    *,
    voice: JsonObject,
    directions: list[JsonObject],
    multi_measure_rest_count: int | None = None,
) -> JsonObject:
    """A page of one staff with one measure holding the voice and directions."""
    measure = sample_voiced_measure_output(voices=[voice])
    measure["directions"] = [*directions]
    measure["multi_measure_rest_count"] = multi_measure_rest_count
    return sample_voiced_page_output(measures=[measure])

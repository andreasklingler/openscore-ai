"""The notes of a voice line in the order they are sung."""

from collections.abc import Iterator

from app.domain.score.model.events import Note, notes_and_rests_of_event
from app.domain.score.views.timed_events import TimedVoiceLine


def notes_of_line(voice_line: TimedVoiceLine) -> Iterator[Note]:
    """Every note of the line, first to last."""
    for voice in voice_line.measures:
        for timed_event in voice.events:
            elements = notes_and_rests_of_event(timed_event.event)
            yield from (element for element in elements if isinstance(element, Note))

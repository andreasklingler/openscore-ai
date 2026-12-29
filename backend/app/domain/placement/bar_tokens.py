"""What the bars of a part sound like, as far as finding them again needs it."""

from difflib import SequenceMatcher

from app.domain.score.model.events import notes_of_event
from app.domain.score.model.measure import Measure
from app.domain.score.model.score import Part

_REST = "rest"


def bar_tokens(measure: Measure) -> tuple[str, ...]:
    """The pitches of the bar in voice order; an event without notes counts as a rest."""
    tokens: list[str] = []
    for voice in measure.voices:
        for event in voice.events:
            notes = notes_of_event(event)
            if notes:
                tokens.extend(repr(note.pitch) for note in notes)
            else:
                tokens.append(_REST)
    return tuple(tokens)


def part_pitches(part: Part) -> tuple[str, ...]:
    """The pitches of all bars of the part, one after the other, without the rests."""
    pitches: list[str] = []
    for measure in part.measures:
        pitches.extend(token for token in bar_tokens(measure) if token != _REST)
    return tuple(pitches)


def common_count(*, first: tuple[str, ...], second: tuple[str, ...]) -> int:
    """How many tokens the two have in common, in order."""
    matcher = SequenceMatcher(a=first, b=second, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks())

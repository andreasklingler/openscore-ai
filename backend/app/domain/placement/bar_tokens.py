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
            if not notes:
                tokens.append(_REST)
                continue
            tokens.extend(repr(note.pitch) for note in notes)
    return tuple(tokens)


def part_tokens(part: Part) -> tuple[str, ...]:
    """The tokens of all bars of the part, one after the other."""
    return tuple(token for measure in part.measures for token in bar_tokens(measure))


def common_count(*, first: tuple[str, ...], second: tuple[str, ...]) -> int:
    """How many tokens the two have in common, in order."""
    matcher = SequenceMatcher(a=first, b=second, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks())

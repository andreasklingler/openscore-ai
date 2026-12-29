"""Write one bar, its neighbours and its doubts as the text the AI reads."""

from typing import assert_never

from app.domain.review.ai_solving.resolutions import Doubt, DoubtfulBar, ToldFact
from app.domain.review.rule_checks.basics.descriptions import describe_key_signature, describe_pitch
from app.domain.score.instruments.transposition import concert_pitch
from app.domain.score.model.events import Chord, Event, Note, Rest
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import effective_signatures


def bar_question_text(*, score: Score, bar: DoubtfulBar) -> str:
    """The music of the doubted bar and its neighbours, then the numbered doubts."""
    names = _element_names(score=score, measure_index=bar.measure_index)
    lines: list[str] = []
    for offset, heading in ((-1, "Bar before"), (0, "The doubted bar"), (1, "Bar after")):
        measure_index = bar.measure_index + offset
        if not 0 <= measure_index < len(score.parts[0].measures):
            continue
        lines.append(f"## {heading}")
        lines.extend(
            _part_line(part=part, measure_index=measure_index, names=names) for part in score.parts
        )
    lines.append("## Doubts")
    lines.extend(_doubt_text(doubt=doubt, names=names) for doubt in bar.doubts)
    return "\n".join(lines)


def told_question_text(*, score: Score, bar: DoubtfulBar, fact: ToldFact) -> str:
    """What the user says, the bar it says this one repeats, then `bar_question_text`."""
    lines = [
        "## What the user says",
        fact.statement,
        f"Selected voices: {', '.join(fact.voice_names)}",
    ]
    if fact.repeat_offset is not None:
        lines.append("## The bar the user says the doubted bar repeats")
        repeated_index = bar.measure_index + fact.repeat_offset
        lines.extend(
            _part_line(part=part, measure_index=repeated_index, names={}) for part in score.parts
        )
    lines.append(bar_question_text(score=score, bar=bar))
    return "\n".join(lines)


def _element_names(*, score: Score, measure_index: int) -> dict[str, str]:
    """A short name, n1, n2, ..., for every note and rest of the doubted bar."""
    element_ids = [
        element_id
        for part in score.parts
        for voice in part.measures[measure_index].voices
        for event in voice.events
        for element_id in _element_ids(event)
    ]
    return {element_id: f"n{number}" for number, element_id in enumerate(element_ids, start=1)}


def _element_ids(event: Event) -> tuple[str, ...]:
    match event:
        case Note() | Rest():
            return (event.element_id,)
        case Chord():
            return tuple(note.element_id for note in event.notes)
        case _:
            assert_never(event)


def _part_line(*, part: Part, measure_index: int, names: dict[str, str]) -> str:
    signatures = effective_signatures(part)[measure_index]
    key_signature = signatures.key_signature
    key = "" if key_signature is None else f", {describe_key_signature(key_signature)}"
    voices = " | ".join(
        ", ".join(_event_text(event=event, part=part, names=names) for event in voice.events)
        for voice in part.measures[measure_index].voices
    )
    return f"{part.name}{key}: {voices}"


def _event_text(*, event: Event, part: Part, names: dict[str, str]) -> str:
    match event:
        case Note():
            return _note_text(note=event, part=part, names=names)
        case Chord():
            notes = " ".join(_note_text(note=note, part=part, names=names) for note in event.notes)
            return f"chord ({notes})"
        case Rest():
            return f"{_name(event.element_id, names)}rest {_length_text(event)}"
        case _:
            assert_never(event)


def _note_text(*, note: Note, part: Part, names: dict[str, str]) -> str:
    sounding = ""
    if part.transposition is not None:
        heard = concert_pitch(note.pitch, transposition=part.transposition)
        sounding = f" (sounds {describe_pitch(heard)})"
    tie = " tied" if note.tied_to_next else ""
    name = _name(note.element_id, names)
    return f"{name}{describe_pitch(note.pitch)}{sounding} {_length_text(note)}{tie}"


def _length_text(event: Note | Rest) -> str:
    dots = "dotted " * event.duration.dots
    return f"{dots}{event.duration.note_value}"


def _name(element_id: str, names: dict[str, str]) -> str:
    return f"{names[element_id]}=" if element_id in names else ""


def _doubt_text(*, doubt: Doubt, names: dict[str, str]) -> str:
    where = names.get(doubt.element_id, "the bar")
    lines = [f"{doubt.number}. About {where}: {doubt.description}"]
    lines.extend(
        f"   fix {number}: {fix.description}" for number, fix in enumerate(doubt.fixes, start=1)
    )
    if doubt.neighbour_pitches:
        neighbours = " or ".join(describe_pitch(pitch) for pitch in doubt.neighbour_pitches)
        lines.append(f"   one step off would be {neighbours}")
    return "\n".join(lines)

"""Name the part and voice an issue is about, for the issue list: "Alto" or "S/A voice 2".

A measure number alone does not say where to look in a score with several parts. Pure domain
code without I/O.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import chain

from app.domain.review.model.issues.duration_issue_target import duration_issue_target
from app.domain.review.model.issues.review_issue import ReviewIssue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.model.events import notes_and_rests_of_event
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score


@dataclass(frozen=True, slots=True, kw_only=True)
class _Target:
    """The part an issue's target is in, and the voice if the issue is about one."""

    part: Part
    voice: Voice | None


def part_and_voice_of_issue(*, issue: ReviewIssue, score: Score) -> str | None:
    """Return the part and voice the issue is about, in words.

    The voice is named where the part has several, such as a joint S/A part or a keyboard
    part, and the staff too where the part is written on several.

    Args:
        issue: The issue, found on `score`.
        score: The score the issue was found on.

    Returns:
        Such as `Alto`, `S/A voice 2` or `Organ staff 2, voice 3`. `None` for a page or score
        issue, and in a score of one part with one voice, where there is nothing to tell apart.
    """
    if issue.target_id is None:
        return None
    target = _find_target(issue=issue, target_id=issue.target_id, score=score)
    if target is None:
        return None
    voices = [voice for measure in target.part.measures for voice in measure.voices]
    has_several_voices = len({voice.voice_number for voice in voices}) > 1
    if len(score.parts) == 1 and not has_several_voices:
        return None
    if target.voice is None or not has_several_voices:
        return target.part.name
    voice_text = f"voice {target.voice.voice_number}"
    if len({voice.staff_number for voice in voices}) > 1:
        return f"{target.part.name} staff {target.voice.staff_number}, {voice_text}"
    return f"{target.part.name} {voice_text}"


def part_name_of_issue(*, issue: ReviewIssue, score: Score) -> str | None:
    """Return the name of the part the issue is about.

    Args:
        issue: The issue, found on `score`.
        score: The score the issue was found on.

    Returns:
        The part's name; `None` for a page or score issue and in a score of one part.
    """
    if issue.target_id is None or len(score.parts) == 1:
        return None
    target = _find_target(issue=issue, target_id=issue.target_id, score=score)
    if target is None:
        return None
    return target.part.name


def _find_target(*, issue: ReviewIssue, target_id: ElementId, score: Score) -> _Target | None:
    """Find a measure, note or rest by its id."""
    duration_target = duration_issue_target(issue.issue_id)
    voice_number = None if duration_target is None else duration_target.voice_number
    for part, measure in _measures_with_their_part(score):
        if measure.element_id == target_id:
            return _Target(
                part=part, voice=_voice_numbered(measure=measure, voice_number=voice_number)
            )
        voice = _voice_holding(measure=measure, element_id=target_id)
        if voice is not None:
            return _Target(part=part, voice=voice)
    return None


def _measures_with_their_part(score: Score) -> Iterator[tuple[Part, Measure]]:
    for part in score.parts:
        for measure in part.measures:
            yield part, measure


def _voice_numbered(*, measure: Measure, voice_number: int | None) -> Voice | None:
    return next((voice for voice in measure.voices if voice.voice_number == voice_number), None)


def _voice_holding(*, measure: Measure, element_id: ElementId) -> Voice | None:
    """The voice of the measure with the note or rest of this id."""
    for voice in measure.voices:
        elements = chain.from_iterable(notes_and_rests_of_event(event) for event in voice.events)
        if any(element.element_id == element_id for element in elements):
            return voice
    return None

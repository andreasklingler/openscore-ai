"""Check changed bars again: a change can make a note clash that did not before.

There is one such second round, so the AI never goes back and forth.
"""

from dataclasses import dataclass, replace

from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.doubts import doubtful_bars
from app.domain.review.ai_solving.resolutions import Certainty, DoubtfulBar, Resolution, Verdict
from app.domain.review.harmony.harmony_check import find_harmony_findings
from app.domain.score.element_id import ElementId, event_id_of_element
from app.domain.score.events import notes_and_rests_of_event
from app.domain.score.score import Score


@dataclass(frozen=True, slots=True, kw_only=True)
class SecondRound:
    """What is asked again after the first round's changes.

    Attributes:
        score: The score with those changes, which the questions are about.
        bars: The doubts of the changed bars; none if the changes clash with nothing.
    """

    score: Score
    bars: tuple[DoubtfulBar, ...]


def second_round(*, score: Score, resolutions: tuple[Resolution, ...]) -> SecondRound:
    """Make the first round's changes and find what looks wrong in the changed bars.

    A changed note that looks wrong is asked about again, and so is another note of a changed
    bar that looked right before.
    """
    corrections = apply_ai_resolutions(
        score=score, resolutions=resolutions, user_changes=UserChanges()
    )
    changed_event_ids = corrections.changed_event_ids
    changed_measure_indexes = _measure_indexes(score=score, event_ids=changed_event_ids)
    findings_before = frozenset(find_harmony_findings(score))
    findings = tuple(
        finding
        for finding in find_harmony_findings(corrections.score)
        if finding.measure_index in changed_measure_indexes
        and (
            finding not in findings_before
            or event_id_of_element(finding.element_id) in changed_event_ids
        )
    )
    return SecondRound(
        score=corrections.score,
        bars=doubtful_bars(score=corrections.score, issues=(), findings=findings),
    )


def verdicts_of_both_rounds(
    *, first: tuple[Verdict, ...], second: tuple[Verdict, ...]
) -> tuple[Verdict, ...]:
    """Take the second answer about a note over the first only where it surely changes it."""
    sure_changes = {
        answer.doubt.element_id: answer
        for answer in second
        if answer.certainty is Certainty.SURE and answer.edits
    }
    revised = tuple(
        answer
        if answer.doubt.element_id not in sure_changes
        else replace(
            answer, edits=sure_changes[answer.doubt.element_id].edits, certainty=Certainty.SURE
        )
        for answer in first
    )
    first_element_ids = {answer.doubt.element_id for answer in first}
    new = tuple(answer for answer in second if answer.doubt.element_id not in first_element_ids)
    return (*revised, *new)


def _measure_indexes(*, score: Score, event_ids: frozenset[ElementId]) -> frozenset[int]:
    return frozenset(
        measure.index
        for part in score.parts
        for measure in part.measures
        for voice in measure.voices
        for event in voice.events
        if event_id_of_element(notes_and_rests_of_event(event)[0].element_id) in event_ids
    )

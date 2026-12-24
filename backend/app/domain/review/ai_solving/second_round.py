"""Check changed bars again: a change can make a note clash that did not before.

There is one such second round, so the AI never goes back and forth.
"""

from dataclasses import dataclass, replace

from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.doubts import doubtful_bars
from app.domain.review.ai_solving.resolutions import Certainty, DoubtfulBar, Resolution, Verdict
from app.domain.review.edits import ReplaceEvent, ScoreEdit
from app.domain.review.harmony.harmony_check import find_harmony_findings
from app.domain.score.element_id import ElementId, event_id_of_element
from app.domain.score.events import Note, notes_and_rests_of_event
from app.domain.score.provenance import NoteReading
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


@dataclass(frozen=True, slots=True, kw_only=True)
class RoundAnswers:
    """The answers of both rounds, and the score before and after the first round's changes."""

    score_as_read: Score
    score_after_first: Score
    first: tuple[Verdict, ...]
    second: tuple[Verdict, ...]


def verdicts_of_both_rounds(answers: RoundAnswers) -> tuple[Verdict, ...]:
    """Take the second answer about a note over the first only where it surely changes it.

    A first answer is revised if it is about that note or its change of it was made; only the
    changes of that note are replaced. A first answer whose change was not made stays as it is.
    A second answer that brings a note back to how it was read leaves no change.
    """
    sure_edits = {
        event_id_of_element(edit.element_id): edit
        for answer in answers.second
        if answer.certainty is Certainty.SURE
        for edit in answer.edits
    }
    notes_after_first = _notes_as_read(answers.score_after_first)
    events_of_first = [
        _events_answered(answer=answer, notes_after_first=notes_after_first)
        for answer in answers.first
    ]
    revised = tuple(
        _revised(answer=answer, events=events, sure_edits=sure_edits)
        for answer, events in zip(answers.first, events_of_first, strict=True)
    )
    answered_events = frozenset[ElementId]().union(*events_of_first)
    new = tuple(
        answer
        for answer in answers.second
        if event_id_of_element(answer.doubt.element_id) not in answered_events
    )
    notes_as_read = _notes_as_read(answers.score_as_read)
    return tuple(
        _without_reverts(answer=answer, notes_as_read=notes_as_read) for answer in (*revised, *new)
    )


def _events_answered(
    *, answer: Verdict, notes_after_first: dict[ElementId, NoteReading]
) -> frozenset[ElementId]:
    """The notes a second answer may revise this one for.

    Those whose change by it was made, and the note it is about, unless its change of that note
    was not made: such a suggestion is still open and stays as it is.
    """
    made: set[ElementId] = set()
    not_made: set[ElementId] = set()
    for edit in answer.edits:
        is_made = isinstance(edit, ReplaceEvent) and edit.replacement == notes_after_first.get(
            edit.element_id
        )
        (made if is_made else not_made).add(event_id_of_element(edit.element_id))
    doubted = event_id_of_element(answer.doubt.element_id)
    return frozenset(made if doubted in not_made else {doubted, *made})


def _revised(
    *, answer: Verdict, events: frozenset[ElementId], sure_edits: dict[ElementId, ScoreEdit]
) -> Verdict:
    """The answer with the second round's changes for the notes it is about."""
    replaced = events & sure_edits.keys()
    if not replaced:
        return answer
    kept = tuple(
        edit for edit in answer.edits if event_id_of_element(edit.element_id) not in replaced
    )
    changes = tuple(sure_edits[event] for event in sorted(replaced))
    # Changes the second round did not look at stay as sure as they were.
    certainty = answer.certainty if kept else Certainty.SURE
    return replace(answer, edits=(*kept, *changes), certainty=certainty)


def _without_reverts(*, answer: Verdict, notes_as_read: dict[ElementId, NoteReading]) -> Verdict:
    """Leave out changes that only write down again what was read."""
    edits = tuple(
        edit
        for edit in answer.edits
        if not isinstance(edit, ReplaceEvent)
        or edit.replacement != notes_as_read.get(edit.element_id)
    )
    return replace(answer, edits=edits)


def _notes_as_read(score: Score) -> dict[ElementId, NoteReading]:
    return {
        element.element_id: NoteReading(
            pitch=element.pitch, duration=element.duration, tied_to_next=element.tied_to_next
        )
        for part in score.parts
        for measure in part.measures
        for voice in measure.voices
        for event in voice.events
        for element in notes_and_rests_of_event(event)
        if isinstance(element, Note)
    }


def _measure_indexes(*, score: Score, event_ids: frozenset[ElementId]) -> frozenset[int]:
    return frozenset(
        measure.index
        for part in score.parts
        for measure in part.measures
        for voice in measure.voices
        for event in voice.events
        if event_id_of_element(notes_and_rests_of_event(event)[0].element_id) in event_ids
    )

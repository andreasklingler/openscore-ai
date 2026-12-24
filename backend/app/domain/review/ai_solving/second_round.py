"""Check changed bars again: a change can make a note clash that did not before.

There is one such second round, so the AI never goes back and forth. Its answers count only when
sure, and only touch changes that were made: what the first round left open stays as it is.
"""

from dataclasses import dataclass, replace

from app.domain.review.ai_solving.applying import UserChanges, apply_ai_resolutions
from app.domain.review.ai_solving.doubts import doubtful_bars
from app.domain.review.ai_solving.resolutions import Certainty, DoubtfulBar, Resolution, Verdict
from app.domain.review.edits import RemoveTie, ReplaceEvent, ScoreEdit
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


@dataclass(frozen=True, slots=True, kw_only=True)
class RoundResults:
    """What both rounds found.

    Attributes:
        score_as_read: The score before any of the AI's changes.
        score_after_first: The score with the first round's changes.
        first: What the first round settled and left to the user.
        second: The answers of the second round.
        sheet_source_number: The part sheet both rounds were about, if they were.
    """

    score_as_read: Score
    score_after_first: Score
    first: tuple[Resolution, ...]
    second: tuple[Verdict, ...]
    sheet_source_number: int | None = None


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


def resolutions_after_second_round(results: RoundResults) -> tuple[Resolution, ...]:
    """Take the sure answers of the second round into what the first one settled.

    A change the first round made of a note is replaced; one that brings the note back to how
    it was read is dropped. A note the first round did not change gets a resolution of its own,
    unless a suggestion about it is still left to the user.
    """
    sure_answers = tuple(
        answer for answer in results.second if answer.certainty is Certainty.SURE and answer.edits
    )
    sure_edits = {
        event_id_of_element(edit.element_id): edit
        for answer in sure_answers
        for edit in answer.edits
    }
    notes_after_first = _notes(results.score_after_first)
    notes_as_read = _notes(results.score_as_read)
    covered_events: set[ElementId] = set()
    resolutions: list[Resolution] = []
    for resolution in results.first:
        if resolution.is_left_to_user:
            covered_events.update(_events_of(resolution))
            resolutions.append(resolution)
            continue
        edits: list[ScoreEdit] = []
        kept_count = 0
        for edit in resolution.edits:
            event = event_id_of_element(edit.element_id)
            if event in sure_edits and _is_made(edit=edit, notes=notes_after_first):
                covered_events.add(event)
                if not _is_as_read(edit=sure_edits[event], notes=notes_as_read):
                    edits.append(sure_edits[event])
            else:
                kept_count += 1
                edits.append(edit)
        if kept_count == len(resolution.edits):
            resolutions.append(resolution)
        else:
            # Changes the second round did not look at stay as sure as they were.
            certainty = resolution.certainty if kept_count else Certainty.SURE
            resolutions.append(replace(resolution, edits=tuple(edits), certainty=certainty))
    resolutions.extend(
        Resolution(
            element_id=answer.doubt.element_id,
            issue_id=None,
            edits=answer.edits,
            certainty=Certainty.SURE,
            sheet_source_number=results.sheet_source_number,
        )
        for answer in sure_answers
        if event_id_of_element(answer.doubt.element_id) not in covered_events
    )
    return tuple(resolutions)


def _events_of(resolution: Resolution) -> set[ElementId]:
    element_ids = (resolution.element_id, *(edit.element_id for edit in resolution.edits))
    return {event_id_of_element(element_id) for element_id in element_ids}


def _is_made(*, edit: ScoreEdit, notes: dict[ElementId, NoteReading]) -> bool:
    note = notes.get(edit.element_id)
    if isinstance(edit, RemoveTie):
        return note is not None and not note.tied_to_next
    return isinstance(edit, ReplaceEvent) and edit.replacement == note


def _is_as_read(*, edit: ScoreEdit, notes: dict[ElementId, NoteReading]) -> bool:
    return isinstance(edit, ReplaceEvent) and edit.replacement == notes.get(edit.element_id)


def _notes(score: Score) -> dict[ElementId, NoteReading]:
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

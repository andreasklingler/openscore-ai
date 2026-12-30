"""Doubt the notes that differ from their twin passage by one step.

A note is doubted when more places speak against it than for it. A place is where a note was
read on the sheet, so one note copied into two parts speaks only once. When two places stand
against each other, both notes are doubted, because which one was misread is not known.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field

from app.domain.review.comparisons.passages import steps_between, twin_note_pairs
from app.domain.review.harmony.note_lines import sounding_notes
from app.domain.review.harmony.pitches import letter_position
from app.domain.review.harmony.single_notes import alteration_in_key
from app.domain.review.model.edits import ReplaceEvent
from app.domain.review.model.issue_id import issue_id_for_element
from app.domain.review.model.issues import IssueLevel, ReviewIssue, SuggestedFix
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import ALLOWED_OCTAVES, Pitch, Step
from app.domain.score.basics.provenance import BoundingBox, NoteReading
from app.domain.score.model.events import Note, notes_and_rests_of_event
from app.domain.score.model.score import Part, Score
from app.domain.score.views.effective_signatures import effective_signatures

TWIN_PASSAGE_CHECK_NAME = "twin_passage"
TWIN_PASSAGE_FINDING_KEY = "pitch"

_STEPS = tuple(Step)

type _ReadPlace = tuple[int, BoundingBox]


@dataclass(frozen=True, slots=True, kw_only=True)
class _WrittenNote:
    """A note as the score has it, with the key written where it stands."""

    note: Note
    key_fifths: int

    def read_place(self) -> _ReadPlace:
        return self.note.provenance.page_number, self.note.provenance.bounding_box


@dataclass(frozen=True, slots=True, kw_only=True)
class _Evidence:
    """What the twins of one note say about it."""

    places_that_agree: set[_ReadPlace] = field(default_factory=set[_ReadPlace])
    places_that_differ: dict[_ReadPlace, int] = field(default_factory=dict[_ReadPlace, int])
    """Each with the steps from the note to what is read there: 1 up, -1 down."""


def find_twin_passage_issues(score: Score) -> tuple[ReviewIssue, ...]:
    """One issue for each note its twin passages speak against, offering their note.

    Args:
        score: The score to check.

    Returns:
        Element issues on the doubted notes.
    """
    written_notes = _written_notes(score)
    evidence = _evidence_by_note(score=score, written_notes=written_notes)
    issues: list[ReviewIssue] = []
    for element_id, of_note in evidence.items():
        is_outvoted = len(of_note.places_that_differ) > len(of_note.places_that_agree)
        is_single_against_single = (
            len(of_note.places_that_differ) == 1 and not of_note.places_that_agree
        )
        if is_outvoted or is_single_against_single:
            issues.extend(_issues_of_note(written=written_notes[element_id], evidence=of_note))
    return tuple(issues)


def _evidence_by_note(
    *, score: Score, written_notes: dict[ElementId, _WrittenNote]
) -> dict[ElementId, _Evidence]:
    evidence: defaultdict[ElementId, _Evidence] = defaultdict(_Evidence)
    for first, second in twin_note_pairs(sounding_notes(score)):
        for note, twin in ((first, second), (second, first)):
            twin_place = written_notes[twin.element_id].read_place()
            if twin_place != written_notes[note.element_id].read_place():
                steps = steps_between(first=note, second=twin)
                _record(evidence=evidence[note.element_id], steps=steps, place=twin_place)
    return dict(evidence)


def _record(*, evidence: _Evidence, steps: int, place: _ReadPlace) -> None:
    """Note what is read at one other place: `steps` from the note, 0 for the same."""
    if steps == 0:
        evidence.places_that_agree.add(place)
    else:
        evidence.places_that_differ[place] = steps


def _issues_of_note(*, written: _WrittenNote, evidence: _Evidence) -> Iterator[ReviewIssue]:
    """The issue, unless the twins disagree on which way the note is off."""
    directions = list(evidence.places_that_differ.values())
    balance = sum(directions)
    if balance == 0:
        return
    offered = _one_step_from(written=written, direction=1 if balance > 0 else -1)
    if offered is None:
        return
    note = written.note
    name = f"{offered.step.value}{offered.octave}"
    replacement = NoteReading(pitch=offered, duration=note.duration, tied_to_next=note.tied_to_next)
    fix = SuggestedFix(
        description=f"Change to {name}",
        edits=(ReplaceEvent(element_id=note.element_id, replacement=replacement),),
    )
    yield ReviewIssue(
        issue_id=issue_id_for_element(
            check_name=TWIN_PASSAGE_CHECK_NAME,
            target_id=note.element_id,
            finding_key=TWIN_PASSAGE_FINDING_KEY,
        ),
        check_name=TWIN_PASSAGE_CHECK_NAME,
        level=IssueLevel.ELEMENT,
        target_id=note.element_id,
        page_number=note.provenance.page_number,
        message=(
            f"Another voice or a repeat of this passage suggests {name} here. "
            "One of them may be read one step off."
        ),
        suggested_action=fix,
    )


def _one_step_from(*, written: _WrittenNote, direction: int) -> Pitch | None:
    """The written note a step up or down, as the key signature has it."""
    position = letter_position(written.note.pitch) + direction
    octave, step_index = divmod(position, len(_STEPS))
    if octave not in ALLOWED_OCTAVES:
        return None
    step = _STEPS[step_index]
    alteration = alteration_in_key(step=step, fifths=written.key_fifths)
    return Pitch(step=step, alteration=alteration, octave=octave)


def _written_notes(score: Score) -> dict[ElementId, _WrittenNote]:
    written_notes: dict[ElementId, _WrittenNote] = {}
    for part in score.parts:
        written_notes.update(_written_notes_of_part(part))
    return written_notes


def _written_notes_of_part(part: Part) -> Iterator[tuple[ElementId, _WrittenNote]]:
    for measure, signatures in zip(part.measures, effective_signatures(part), strict=True):
        key_signature = signatures.key_signature
        key_fifths = 0 if key_signature is None else key_signature.fifths
        for voice in measure.voices:
            for event in voice.events:
                for element in notes_and_rests_of_event(event):
                    if isinstance(element, Note):
                        written = _WrittenNote(note=element, key_fifths=key_fifths)
                        yield element.element_id, written

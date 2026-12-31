from dataclasses import replace
from uuid import uuid4

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import ScoreVersion
from app.domain.learning.habit_descriptions import describe_habit
from app.domain.learning.misreads import (
    CorrectedPiece,
    MisreadKind,
    habits_among,
    misreads_of_piece,
)
from app.domain.review.model.edits.note_edit_types import ReplaceEvent
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.model.events import Note
from app.domain.score.model.score import Score
from tests.unit.domain.review.rule_checks.score_builders import (
    measure_with_events,
    quarter_note,
    score_of,
)
from tests.unit.domain.sample_elements import QUARTER

NOTE_ID = "P1-pg1-m1-v1-e1"
E4_ON_THE_FIRST_LINE = Pitch(step=Step.E, alteration=0, octave=4)


def _score_with_pitch(pitch: Pitch) -> Score:
    note: Note = replace(quarter_note(NOTE_ID), pitch=pitch)
    return score_of(measure_with_events(index=0, events=(note,)))


def _correction_to(pitch: Pitch) -> RecordedDecision:
    reading = NoteReading(pitch=pitch, duration=QUARTER, tied_to_next=False)
    return RecordedDecision(
        job_id=JobId(uuid4()),
        issue_id=IssueId(f"user_correction:{NOTE_ID}:v1"),
        kind=DecisionKind.ACCEPT,
        seen_score_version=ScoreVersion(1),
        produced_score_version=ScoreVersion(2),
        accepted_edits=(
            ReplaceEvent(element_id=quarter_note(NOTE_ID).element_id, replacement=reading),
        ),
    )


def _misreads(*, read: Pitch, corrected: Pitch) -> tuple[MisreadKind, ...]:
    piece = CorrectedPiece(
        first_reading=_score_with_pitch(read),
        latest=_score_with_pitch(corrected),
        accepted_decisions=(_correction_to(corrected),),
    )
    return misreads_of_piece(piece)


def test_a_note_moved_down_a_step_was_read_one_step_too_high() -> None:
    read = Pitch(step=Step.F, alteration=0, octave=4)

    misreads = _misreads(read=read, corrected=E4_ON_THE_FIRST_LINE)

    assert misreads == (MisreadKind(written_position=0, steps=1),)


def test_a_note_moved_far_or_only_altered_is_no_misreading() -> None:
    far = Pitch(step=Step.C, alteration=0, octave=5)
    altered = Pitch(step=Step.E, alteration=1, octave=4)

    assert _misreads(read=far, corrected=E4_ON_THE_FIRST_LINE) == ()
    assert _misreads(read=altered, corrected=E4_ON_THE_FIRST_LINE) == ()


def test_three_corrections_of_one_kind_make_a_habit() -> None:
    often = MisreadKind(written_position=0, steps=1)
    twice = MisreadKind(written_position=4, steps=-1)

    habits = habits_among([often, twice, often, twice, often])

    assert habits == frozenset({often})


def test_a_habit_is_said_in_words() -> None:
    habit = MisreadKind(written_position=-1, steps=1)

    assert describe_habit(habit) == "Notes just below the staff have been read one step too high."

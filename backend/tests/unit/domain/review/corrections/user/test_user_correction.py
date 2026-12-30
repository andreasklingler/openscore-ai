from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.review.ai_solving.resolutions import Certainty, Resolution
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.corrections.user.user_correction import (
    CorrectedByUser,
    ImpossibleCorrectionError,
    NoteCorrection,
    NoteRemoval,
    StoredReview,
    SubmittedCorrection,
    correct_note,
)
from app.domain.review.handling.score_replacement import (
    score_with_measure_replaced,
    score_without_event,
)
from app.domain.review.model.edits.note_edit_types import InsertEvent
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.records.recorded_decisions import voices_corrected_by_user
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import ElementId, element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading, RestReading
from app.domain.score.model.events import Chord, Note
from app.domain.score.model.score import Score
from tests.support.sample_part_scores import QUARTER
from tests.support.sample_scores import score_with_a_tie_over_the_bar_line
from tests.unit.domain.review.ai_solving.builders import (
    SOPRANO_NOTE,
    change_to_d,
    issue_about,
    two_part_score,
)

SECOND_NOTE = element_id_from_text("P1-pg1-m1-v1-e2")


def _reading(step: Step) -> NoteReading:
    return NoteReading(pitch=Pitch(step=step, alteration=0, octave=4), duration=QUARTER)


def _ai_change(edit: ScoreEdit) -> Resolution:
    return Resolution(
        element_id=SOPRANO_NOTE,
        issue_id=issue_about(SOPRANO_NOTE).issue_id,
        edits=(edit,),
        certainty=Certainty.SURE,
    )


def _correct_second_note_to_a(*, resolutions: tuple[Resolution, ...]) -> CorrectedByUser:
    correction = NoteCorrection(
        element_id=SECOND_NOTE, expected=_reading(Step.D), replacement=_reading(Step.A)
    )
    return correct_note(
        review=StoredReview(saved_score=two_part_score(), decisions=(), resolutions=resolutions),
        submitted=SubmittedCorrection(
            job_id=JobId(uuid4()),
            correction=correction,
            seen_score_version=FIRST_SCORE_VERSION,
        ),
    )


def _soprano_steps(score: Score) -> list[Step]:
    events = score.parts[0].measures[0].voices[0].events
    return [event.pitch.step for event in events if isinstance(event, Note)]


def test_an_earlier_change_of_the_ai_in_the_bar_stays_after_a_correction() -> None:
    resolutions = (_ai_change(change_to_d()),)
    corrected = _correct_second_note_to_a(resolutions=resolutions)

    shown = apply_automatic_corrections(
        score=corrected.score, decisions=(corrected.decision,), resolutions=resolutions
    )

    assert _soprano_steps(shown.score) == [Step.D, Step.A, Step.E, Step.F]


def test_the_ai_adds_no_note_to_a_bar_the_user_corrected() -> None:
    corrected = _correct_second_note_to_a(resolutions=())
    insert = InsertEvent(
        element_id=ElementId("P1-pg1-m1"),
        voice_number=1,
        event_id=element_id_from_text("P1-pg1-m1-v1-e9"),
        previous_element_id=None,
        content=_reading(Step.B),
    )

    shown = apply_automatic_corrections(
        score=corrected.score,
        decisions=(corrected.decision,),
        resolutions=(_ai_change(insert),),
    )

    assert _soprano_steps(shown.score) == [Step.C, Step.A, Step.E, Step.F]


def test_one_note_of_a_chord_cannot_become_a_rest() -> None:
    chord_note = element_id_from_text("P1-pg1-m1-v1-e1-n1")
    score = two_part_score()
    correction = NoteCorrection(
        element_id=chord_note,
        expected=_reading(Step.C),
        replacement=RestReading(duration=QUARTER),
    )
    with pytest.raises(ImpossibleCorrectionError):
        correct_note(
            review=StoredReview(saved_score=score, decisions=(), resolutions=()),
            submitted=SubmittedCorrection(
                job_id=JobId(uuid4()),
                correction=correction,
                seen_score_version=FIRST_SCORE_VERSION,
            ),
        )


def test_one_note_of_a_chord_keeps_the_chords_length() -> None:
    chord_note = element_id_from_text("P1-pg1-m1-v1-e1-n1")
    correction = NoteCorrection(
        element_id=chord_note,
        expected=_reading(Step.C),
        replacement=replace(_reading(Step.C), duration=Duration(note_value=NoteValue.HALF)),
    )
    with pytest.raises(ImpossibleCorrectionError):
        correct_note(
            review=StoredReview(saved_score=two_part_score(), decisions=(), resolutions=()),
            submitted=SubmittedCorrection(
                job_id=JobId(uuid4()),
                correction=correction,
                seen_score_version=FIRST_SCORE_VERSION,
            ),
        )


def test_removing_one_note_of_a_chord_keeps_the_other() -> None:
    score = two_part_score()
    measure = score.parts[0].measures[0]
    voice = measure.voices[0]
    first = voice.events[0]
    assert isinstance(first, Note)
    chord = Chord(
        notes=(
            replace(first, element_id=element_id_from_text("P1-pg1-m1-v1-e1-n1")),
            replace(first, element_id=element_id_from_text("P1-pg1-m1-v1-e1-n2")),
        )
    )
    chord_voice = replace(voice, events=(chord, *voice.events[1:]))
    chord_score = score_with_measure_replaced(
        score=score, new_measure=replace(measure, voices=(chord_voice,))
    )
    removal = NoteRemoval(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1-n1"), expected=_reading(Step.C)
    )

    corrected = correct_note(
        review=StoredReview(saved_score=chord_score, decisions=(), resolutions=()),
        submitted=SubmittedCorrection(
            job_id=JobId(uuid4()),
            correction=removal,
            seen_score_version=FIRST_SCORE_VERSION,
        ),
    )

    left = corrected.score.parts[0].measures[0].voices[0].events[0]
    assert left == replace(first, element_id=element_id_from_text("P1-pg1-m1-v1-e1-n2"))


def test_a_removed_note_is_also_gone_from_what_was_read() -> None:
    score = two_part_score()
    measure = score.parts[0].measures[0]
    voice = measure.voices[0]
    pre_corrected = replace(voice, events_as_read=voice.events)
    pre_corrected_score = score_with_measure_replaced(
        score=score, new_measure=replace(measure, voices=(pre_corrected,))
    )

    removed = score_without_event(score=pre_corrected_score, element_id=SECOND_NOTE)

    events_as_read = removed.parts[0].measures[0].voices[0].events_as_read
    assert events_as_read == removed.parts[0].measures[0].voices[0].events


def test_a_new_pitch_of_tied_notes_locks_both_their_bars() -> None:
    score = score_with_a_tie_over_the_bar_line()
    tied_reading = replace(_reading(Step.C), tied_to_next=True)
    correction = NoteCorrection(
        element_id=element_id_from_text("P1-pg1-m1-v1-e1"),
        expected=tied_reading,
        replacement=replace(tied_reading, pitch=Pitch(step=Step.D, alteration=0, octave=4)),
    )

    corrected = correct_note(
        review=StoredReview(saved_score=score, decisions=(), resolutions=()),
        submitted=SubmittedCorrection(
            job_id=JobId(uuid4()),
            correction=correction,
            seen_score_version=FIRST_SCORE_VERSION,
        ),
    )

    locked = voices_corrected_by_user((corrected.decision,))
    assert locked == {"P1-pg1-m1-v1", "P1-pg1-m2-v1"}

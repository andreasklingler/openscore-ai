from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION, next_score_version
from app.domain.review.corrections.automatic.page_key_slip import confirmed_element_ids
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.review.handling.score_replacement import StaleEditError
from app.domain.review.model.edits.note_edit_types import AddChordNote, RemoveChordNote
from app.domain.review.model.issues.issue_id import IssueId
from app.domain.review.model.records.decisions import DecisionKind
from app.domain.review.model.records.recorded_decisions import RecordedDecision
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.marks.lyrics import Lyric, Syllabic
from app.domain.score.model.events import Chord, Note
from app.domain.score.model.score import Score
from tests.support.sample_scores import score_with_a_tie_between_two_notes

NOTE_ID = element_id_from_text("P1-pg1-m1-v1-e1")
ADDED_ID = element_id_from_text("P1-pg1-m1-v1-e1-n1")
ADDITION = AddChordNote(
    element_id=NOTE_ID, note_id=ADDED_ID, pitch=Pitch(step=Step.E, alteration=0, octave=4)
)
WORD = (Lyric(text="la", syllabic=Syllabic.SINGLE),)


def _sung_score() -> Score:
    score = score_with_a_tie_between_two_notes()
    (part,) = score.parts
    (measure,) = part.measures
    (voice,) = measure.voices
    note = voice.events[0]
    assert isinstance(note, Note)
    doubted = replace(note.provenance, confidence=0.3)
    sung_note = replace(note, lyrics=WORD, provenance=doubted)
    sung_voice = replace(voice, events=(sung_note, *voice.events[1:]))
    sung_measure = replace(measure, voices=(sung_voice,))
    return Score(parts=(replace(part, measures=(sung_measure,)),))


def _first_chord(score: Score) -> Chord:
    chord = score.parts[0].measures[0].voices[0].events[0]
    assert isinstance(chord, Chord)
    return chord


def _decision_with(edit: AddChordNote) -> RecordedDecision:
    return RecordedDecision(
        job_id=JobId(uuid4()),
        issue_id=IssueId(f"user_correction:{edit.element_id}:version1"),
        kind=DecisionKind.ACCEPT,
        seen_score_version=FIRST_SCORE_VERSION,
        produced_score_version=next_score_version(FIRST_SCORE_VERSION),
        accepted_edits=(edit,),
    )


def test_an_added_note_is_sure_and_has_no_words_of_its_own() -> None:
    chord = _first_chord(apply_score_edit(score=_sung_score(), edit=ADDITION))

    added = chord.notes[1]

    assert (added.provenance.confidence, added.lyrics) == (1.0, ())


def test_the_words_stay_when_the_note_that_had_them_is_removed() -> None:
    with_chord = apply_score_edit(score=_sung_score(), edit=ADDITION)

    left = apply_score_edit(score=with_chord, edit=RemoveChordNote(element_id=NOTE_ID))

    note = left.parts[0].measures[0].voices[0].events[0]
    assert isinstance(note, Note)
    assert (note.element_id, note.lyrics) == (ADDED_ID, WORD)


def test_adding_a_note_whose_id_is_taken_no_longer_fits_the_score() -> None:
    with_chord = apply_score_edit(score=_sung_score(), edit=ADDITION)

    with pytest.raises(StaleEditError):
        apply_score_edit(score=with_chord, edit=ADDITION)


def test_an_added_note_counts_as_the_users() -> None:
    decision = _decision_with(ADDITION)

    assert ADDED_ID in confirmed_element_ids((decision,))

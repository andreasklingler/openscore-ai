from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.review.corrections.user.annotation_changes import ImpossibleCorrectionError
from app.domain.review.corrections.user.correction_undo import (
    ScoresAroundCorrection,
    undo_correction,
)
from app.domain.review.corrections.user.key_change import KeySignatureChange
from app.domain.review.corrections.user.user_correction import (
    CorrectedByUser,
    StoredReview,
    SubmittedCorrection,
    correct_note,
)
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.model.events import Note
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Part, Score, Transposition
from app.domain.score.views.effective_signatures import effective_signatures
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.placement.sample_scans import Bar, score_of_parts

C_MAJOR = KeySignature(fifths=0)
G_MAJOR = KeySignature(fifths=1)
D_MAJOR = KeySignature(fifths=2)
F_MAJOR = KeySignature(fifths=-1)
B_FLAT_TRUMPET = Transposition(semitones=-2, diatonic_steps=-1)
FIRST_NOTE = element_id_from_text("P1-pg1-m1-v1-e1")


def _with_keys(part: Part, keys: tuple[KeySignature | None, ...]) -> Part:
    measures = tuple(
        replace(measure, printed_key_signature=key)
        for measure, key in zip(part.measures, keys, strict=True)
    )
    return replace(part, measures=measures)


def _in_system(measure: Measure, system_number: int) -> Measure:
    provenance = replace(measure.provenance, system_number=system_number)
    return replace(measure, provenance=provenance)


def _score(keys: tuple[KeySignature | None, ...]) -> Score:
    """A choir part and a trumpet part, every bar with an F and a C, the last on a new line."""
    bars = tuple(Bar(steps="FC") for _ in keys)
    score = score_of_parts(bars, bars)
    choir, trumpet = (_with_keys(part, keys) for part in score.parts)
    choir, trumpet = (
        replace(
            part,
            measures=(*part.measures[:-1], _in_system(part.measures[-1], system_number=2)),
        )
        for part in (choir, trumpet)
    )
    return replace(score, parts=(choir, replace(trumpet, transposition=B_FLAT_TRUMPET)))


def _set_key(*, score: Score, wanted: KeySignature) -> CorrectedByUser:
    seen = effective_signatures(score.parts[0])[0].key_signature
    reading = NoteReading(pitch=Pitch(step=Step.F, alteration=0, octave=4), duration=QUARTER)
    change = KeySignatureChange(
        element_id=FIRST_NOTE,
        expected=reading,
        expected_key_signature=seen,
        key_signature=wanted,
    )
    return correct_note(
        review=StoredReview(saved_score=score, decisions=(), resolutions=()),
        submitted=SubmittedCorrection(
            job_id=JobId(uuid4()), correction=change, seen_score_version=FIRST_SCORE_VERSION
        ),
    )


def _printed_keys(part: Part) -> list[KeySignature | None]:
    return [measure.printed_key_signature for measure in part.measures]


def _alterations(part: Part) -> list[list[int]]:
    """The alterations of the F and the C of every bar."""
    return [
        [
            element.pitch.alteration
            for element in notes_and_rests_of_measure(measure)
            if isinstance(element, Note)
        ]
        for measure in part.measures
    ]


def test_every_part_gets_the_key_as_it_writes_it_and_the_notes_follow() -> None:
    score = _score((None, None))

    corrected = _set_key(score=score, wanted=G_MAJOR)

    choir, trumpet = corrected.score.parts
    assert (_printed_keys(choir)[0], _printed_keys(trumpet)[0]) == (
        G_MAJOR,
        KeySignature(fifths=3),
    )
    assert _alterations(choir) == [[1, 0], [1, 0]]
    assert _alterations(trumpet) == [[1, 1], [1, 1]]


def test_a_key_written_again_on_a_new_line_changes_and_another_key_stays() -> None:
    repeated = _score((C_MAJOR, None, C_MAJOR))
    changing = _score((C_MAJOR, F_MAJOR, None))

    after_repeat = _set_key(score=repeated, wanted=G_MAJOR)
    after_change = _set_key(score=changing, wanted=G_MAJOR)

    assert _printed_keys(after_repeat.score.parts[0]) == [G_MAJOR, None, G_MAJOR]
    assert _printed_keys(after_change.score.parts[0]) == [G_MAJOR, F_MAJOR, None]
    assert _alterations(after_change.score.parts[0]) == [[1, 0], [0, 0], [0, 0]]


def test_an_undo_gives_back_the_keys_and_the_notes() -> None:
    before = _score((C_MAJOR, None))
    corrected = _set_key(score=before, wanted=D_MAJOR)
    scores = ScoresAroundCorrection(current=corrected.score, before=before, after=corrected.score)

    undone = undo_correction(scores=scores, correction=corrected.decision)

    assert undone.score == before


def test_the_key_the_bar_already_has_is_refused() -> None:
    score = _score((G_MAJOR,))
    trumpet = _with_keys(score.parts[1], (KeySignature(fifths=3),))

    with pytest.raises(ImpossibleCorrectionError):
        _set_key(score=replace(score, parts=(score.parts[0], trumpet)), wanted=G_MAJOR)

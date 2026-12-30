from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.jobs.job import JobId
from app.domain.jobs.score_versions import FIRST_SCORE_VERSION
from app.domain.review.corrections.automatic.automatic_corrections import (
    apply_automatic_corrections,
)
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
from app.domain.review.handling.apply_fix import apply_score_edit
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
    measure_and_voice_of,
    voice_id_of_element,
)
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading
from app.domain.score.basics.signatures import KeySignature
from app.domain.score.model.events import Note
from app.domain.score.model.measure import Measure, notes_and_rests_of_measure
from app.domain.score.model.score import Part, Score, Transposition
from app.domain.score.views.effective_signatures import effective_signatures
from app.domain.score.views.playback_order import bar_index_of
from tests.support.sample_part_scores import QUARTER
from tests.unit.domain.placement.sample_scans import Bar, score_of_parts

C_MAJOR = KeySignature(fifths=0)
G_MAJOR = KeySignature(fifths=1)
D_MAJOR = KeySignature(fifths=2)
F_MAJOR = KeySignature(fifths=-1)
B_FLAT_TRUMPET = Transposition(semitones=-2, diatonic_steps=-1)
FIRST_NOTE = element_id_from_text("P1-pg1-m1-v1-e1")
SECOND_BAR_NOTE = element_id_from_text("P1-pg1-m2-v1-e1")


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


def _with_last_note_flat(measure: Measure) -> Measure:
    voice = measure.voices[0]
    last = voice.events[-1]
    assert isinstance(last, Note)
    flat = replace(last, pitch=replace(last.pitch, alteration=-1))
    return replace(measure, voices=(replace(voice, events=(*voice.events[:-1], flat)),))


def _with_last_note_tied(measure: Measure) -> Measure:
    """The bar's last note made an F that is tied over."""
    voice = measure.voices[0]
    last = voice.events[-1]
    assert isinstance(last, Note)
    pitch = Pitch(step=Step.F, alteration=0, octave=4)
    tied = replace(last, pitch=pitch, tied_to_next=True)
    return replace(measure, voices=(replace(voice, events=(*voice.events[:-1], tied)),))


def _set_key(*, score: Score, wanted: KeySignature) -> CorrectedByUser:
    return _set_key_at(score=score, note=FIRST_NOTE, wanted=wanted)


def _set_key_from_the_second_bar(*, score: Score, wanted: KeySignature) -> CorrectedByUser:
    return _set_key_at(score=score, note=SECOND_BAR_NOTE, wanted=wanted)


def _set_key_at(*, score: Score, note: ElementId, wanted: KeySignature) -> CorrectedByUser:
    shown = apply_automatic_corrections(score=score, decisions=()).score
    bar_index = bar_index_of(
        score=shown, measure_id=measure_and_voice_of(voice_id_of_element(note))[0]
    )
    assert bar_index is not None
    seen = effective_signatures(shown.parts[0])[bar_index].key_signature
    reading = NoteReading(pitch=Pitch(step=Step.F, alteration=0, octave=4), duration=QUARTER)
    change = KeySignatureChange(
        element_id=note,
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


def test_a_note_tied_from_before_the_change_keeps_its_pitch() -> None:
    score = _score((C_MAJOR, None))
    choir = score.parts[0]
    first_bar, second_bar = choir.measures
    choir = replace(choir, measures=(_with_last_note_tied(first_bar), second_bar))
    score = replace(score, parts=(choir, score.parts[1]))

    corrected = _set_key_from_the_second_bar(score=score, wanted=G_MAJOR)

    assert _alterations(corrected.score.parts[0]) == [[0, 0], [0, 0]]


def test_a_key_a_transposing_part_cannot_write_is_refused() -> None:
    score = _score((C_MAJOR,))

    with pytest.raises(ImpossibleCorrectionError):
        _set_key(score=score, wanted=KeySignature(fifths=6))


def test_a_page_read_again_keeps_the_change_on_the_bars_it_was_made_for() -> None:
    before = _score((C_MAJOR, None))
    corrected = _set_key(score=before, wanted=G_MAJOR)
    longer = _score((C_MAJOR, None, C_MAJOR))

    replayed = longer
    for edit in corrected.decision.accepted_edits:
        replayed = apply_score_edit(score=replayed, edit=edit)

    assert _printed_keys(replayed.parts[0]) == [G_MAJOR, None, C_MAJOR]


def _score_with_a_page_read_in_a_wrong_key() -> Score:
    """The choir's second page was read in one flat, so its B is read as B flat."""
    first, later = Bar(steps="FB"), Bar(steps="FB", page_number=2)
    bars = (first, later, later)
    score = score_of_parts(bars, bars)
    choir = _with_keys(score.parts[0], (C_MAJOR, F_MAJOR, None))
    measures = (choir.measures[0], *map(_with_last_note_flat, choir.measures[1:]))
    trumpet = _with_keys(score.parts[1], (D_MAJOR, D_MAJOR, None))
    parts = (replace(choir, measures=measures), replace(trumpet, transposition=B_FLAT_TRUMPET))
    return replace(score, parts=parts)


@pytest.mark.parametrize("note", ["P1-pg1-m1-v1-e1", "P1-pg2-m2-v1-e1", "P1-pg2-m3-v1-e1"])
def test_a_key_set_around_a_wrongly_read_page_keeps_its_notes_corrected(note: str) -> None:
    score = _score_with_a_page_read_in_a_wrong_key()

    corrected = _set_key_at(score=score, note=element_id_from_text(note), wanted=G_MAJOR)
    reshown = apply_automatic_corrections(score=corrected.score, decisions=(corrected.decision,))

    choir = reshown.score.parts[0]
    assert effective_signatures(choir)[2].key_signature == G_MAJOR
    assert [alterations[1] for alterations in _alterations(choir)] == [0, 0, 0]


def test_the_key_the_bar_already_has_is_refused() -> None:
    score = _score((G_MAJOR,))
    trumpet = _with_keys(score.parts[1], (KeySignature(fifths=3),))

    with pytest.raises(ImpossibleCorrectionError):
        _set_key(score=replace(score, parts=(score.parts[0], trumpet)), wanted=G_MAJOR)

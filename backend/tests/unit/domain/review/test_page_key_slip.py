from dataclasses import replace

from app.domain.review.apply_fix import apply_suggested_fix
from app.domain.review.automatic_corrections import apply_automatic_corrections
from app.domain.review.corrected_score import AutomaticCorrections
from app.domain.score.events import Note
from app.domain.score.measure import Measure
from app.domain.score.pitch import Pitch, Step
from app.domain.score.score import Part, Score
from app.domain.score.signatures import KeySignature
from app.domain.score.transposition import Transposition
from tests.sample_part_scores import PartNotes, score_of_parts

ONE_FLAT = KeySignature(fifths=-1)
TWO_FLATS = KeySignature(fifths=-2)
IN_B = Transposition(diatonic_steps=-1, semitones=-2)


def on_two_pages(*, part: Part, keys: tuple[KeySignature, KeySignature]) -> Part:
    measures: list[Measure] = []
    for page_number, (measure, key) in enumerate(zip(part.measures, keys, strict=True), start=1):
        provenance = replace(measure.provenance, page_number=page_number)
        measures.append(replace(measure, printed_key_signature=key, provenance=provenance))
    return replace(part, measures=tuple(measures))


def with_e_flat_on_page_two(part: Part) -> Part:
    first, second = part.measures
    (voice,) = second.voices
    note = voice.events[0]
    assert isinstance(note, Note)
    flat = replace(note, pitch=Pitch(step=Step.E, alteration=-1, octave=4))
    voice = replace(voice, events=(flat,))
    return replace(part, measures=(first, replace(second, voices=(voice,))))


def two_pages(*, trumpet_keys: tuple[KeySignature, KeySignature]) -> Score:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("C", "E")),
        PartNotes(part_id="P2", name="Trumpet", measures=("C", "C")),
    )
    soprano, trumpet = score.parts
    soprano = with_e_flat_on_page_two(on_two_pages(part=soprano, keys=(ONE_FLAT, TWO_FLATS)))
    trumpet = replace(on_two_pages(part=trumpet, keys=trumpet_keys), transposition=IN_B)
    return replace(score, parts=(soprano, trumpet))


def corrected(score: Score) -> AutomaticCorrections:
    return apply_automatic_corrections(score=score, undone_issue_ids=frozenset())


def second_page_pitch(score: Score) -> Pitch:
    note = score.parts[0].measures[1].voices[0].events[0]
    assert isinstance(note, Note)
    return note.pitch


def test_a_key_only_the_reading_changed_is_corrected() -> None:
    sharp = KeySignature(fifths=1)

    result = corrected(two_pages(trumpet_keys=(sharp, sharp)))

    assert second_page_pitch(result.score).alteration == 0
    assert result.score.parts[0].measures[1].printed_key_signature is None
    (issue,) = result.issues
    assert issue.is_pre_corrected
    assert issue.undo_fix_index() == 0
    assert "1 note changed" in issue.message


def test_an_undone_correction_leaves_the_score_as_read() -> None:
    sharp = KeySignature(fifths=1)
    score = two_pages(trumpet_keys=(sharp, sharp))
    (issue,) = corrected(score).issues

    result = apply_automatic_corrections(score=score, undone_issue_ids=frozenset({issue.issue_id}))

    assert result == AutomaticCorrections(score=score, issues=())
    (undo,) = issue.offered_fixes()
    assert apply_suggested_fix(score=score, fix=undo) == score


def test_without_an_unchanged_transposing_part_nothing_is_corrected() -> None:
    score = two_pages(trumpet_keys=(KeySignature(fifths=1), KeySignature(fifths=0)))

    assert corrected(score) == AutomaticCorrections(score=score, issues=())

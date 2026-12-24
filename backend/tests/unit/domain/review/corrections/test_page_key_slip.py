from dataclasses import replace
from uuid import UUID

from app.domain.jobs.job import (
    JobId,
)
from app.domain.jobs.score_versions import (
    ScoreVersion,
)
from app.domain.review.corrections.automatic_corrections import (
    apply_automatic_corrections,
)
from app.domain.review.handling.apply_fix import (
    apply_suggested_fix,
)
from app.domain.review.model.corrected_score import (
    AutomaticCorrections,
)
from app.domain.review.model.decisions import (
    DecisionKind,
)
from app.domain.review.model.edits import (
    ReplaceEvent,
    ScoreEdit,
)
from app.domain.review.model.issue_id import (
    IssueId,
)
from app.domain.review.model.recorded_decisions import (
    RecordedDecision,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    NoteReading,
)
from app.domain.score.basics.signatures import (
    KeySignature,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.model.events import (
    Note,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.support.sample_part_scores import PartNotes, score_of_parts

ONE_FLAT = KeySignature(fifths=-1)
TWO_FLATS = KeySignature(fifths=-2)
IN_B = Transposition(diatonic_steps=-1, semitones=-2)


def on_pages(*, part: Part, keys: tuple[KeySignature, ...]) -> Part:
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


def accepted(*, issue_id: IssueId, edits: tuple[ScoreEdit, ...]) -> RecordedDecision:
    return RecordedDecision(
        job_id=JobId(UUID(int=1)),
        issue_id=issue_id,
        kind=DecisionKind.ACCEPT,
        seen_score_version=ScoreVersion(1),
        produced_score_version=ScoreVersion(2),
        accepted_edits=edits,
    )


def two_pages(*, trumpet_keys: tuple[KeySignature, KeySignature]) -> Score:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("C", "E")),
        PartNotes(part_id="P2", name="Trumpet", measures=("C", "C")),
    )
    soprano, trumpet = score.parts
    soprano = with_e_flat_on_page_two(on_pages(part=soprano, keys=(ONE_FLAT, TWO_FLATS)))
    trumpet = replace(on_pages(part=trumpet, keys=trumpet_keys), transposition=IN_B)
    return replace(score, parts=(soprano, trumpet))


def corrected(score: Score) -> AutomaticCorrections:
    return apply_automatic_corrections(score=score, decisions=())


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

    (undo,) = issue.offered_fixes()
    decision = accepted(issue_id=issue.issue_id, edits=undo.edits)

    result = apply_automatic_corrections(score=score, decisions=(decision,))

    assert result == AutomaticCorrections(score=score, issues=())
    assert apply_suggested_fix(score=score, fix=undo) == score


def test_without_an_unchanged_transposing_part_nothing_is_corrected() -> None:
    score = two_pages(trumpet_keys=(KeySignature(fifths=1), KeySignature(fifths=0)))

    assert corrected(score) == AutomaticCorrections(score=score, issues=())


def test_a_note_the_user_put_there_is_not_corrected() -> None:
    sharp = KeySignature(fifths=1)
    score = two_pages(trumpet_keys=(sharp, sharp))
    e_flat = NoteReading(
        pitch=Pitch(step=Step.E, alteration=-1, octave=4),
        duration=Duration(note_value=NoteValue.QUARTER),
    )
    edit = ReplaceEvent(element_id=ElementId("P1-pg1-m2-v1-e1"), replacement=e_flat)
    decision = accepted(issue_id=IssueId("low_confidence:P1-pg1-m2-v1-e1:x"), edits=(edit,))

    result = apply_automatic_corrections(score=score, decisions=(decision,))

    assert second_page_pitch(result.score).alteration == -1


def test_a_right_page_after_a_slip_is_not_turned_into_the_wrong_key() -> None:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("C", "E", "E")),
        PartNotes(part_id="P2", name="Trumpet", measures=("C", "C", "C")),
    )
    soprano, trumpet = score.parts
    sharp = KeySignature(fifths=1)
    soprano = on_pages(part=soprano, keys=(ONE_FLAT, TWO_FLATS, ONE_FLAT))
    trumpet = replace(on_pages(part=trumpet, keys=(sharp, sharp, sharp)), transposition=IN_B)

    result = corrected(replace(score, parts=(soprano, trumpet)))

    assert [issue.page_number for issue in result.issues] == [2]
    third = result.score.parts[0].measures[2].voices[0].events[0]
    assert isinstance(third, Note)
    assert third.pitch.alteration == 0


def test_a_change_one_transposing_part_shows_too_is_kept() -> None:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("C", "E")),
        PartNotes(part_id="P2", name="Trumpet", measures=("C", "C")),
        PartNotes(part_id="P3", name="Horn", measures=("C", "C")),
    )
    soprano, trumpet, horn = score.parts
    sharp = KeySignature(fifths=1)
    soprano = on_pages(part=soprano, keys=(ONE_FLAT, TWO_FLATS))
    trumpet = replace(on_pages(part=trumpet, keys=(sharp, sharp)), transposition=IN_B)
    natural = KeySignature(fifths=0)
    horn = replace(on_pages(part=horn, keys=(sharp, natural)), transposition=IN_B)

    assert corrected(replace(score, parts=(soprano, trumpet, horn))).issues == ()


def test_a_real_change_after_a_slip_page_stays() -> None:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("C", "E", "F")),
        PartNotes(part_id="P2", name="Trumpet", measures=("C", "C", "C")),
    )
    soprano, trumpet = score.parts
    sharp, two_sharps = KeySignature(fifths=1), KeySignature(fifths=2)
    soprano = on_pages(part=soprano, keys=(ONE_FLAT, TWO_FLATS, TWO_FLATS))
    trumpet = on_pages(part=trumpet, keys=(sharp, sharp, two_sharps))
    trumpet = replace(trumpet, transposition=IN_B)

    result = corrected(replace(score, parts=(soprano, trumpet)))

    third = result.score.parts[0].measures[2]
    assert third.printed_key_signature == TWO_FLATS

from dataclasses import replace

import pytest

from app.domain.review.handling.apply_fix import (
    StaleEditError,
    apply_score_edit,
    apply_suggested_fix,
)
from app.domain.review.model.edits import (
    RemoveTie,
    ReplaceEvent,
    SetPrintedClef,
    SetPrintedKeySignature,
)
from app.domain.review.model.issues import (
    SuggestedFix,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    ElementId,
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.provenance import (
    AlternativeReading,
    BoundingBox,
    NoteReading,
    Provenance,
    ProvenanceOrigin,
    RestReading,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.unit.domain.sample_elements import MIDDLE_C, QUARTER, sample_measure

MEASURE_ID = ElementId("P1-pg2-m1")
TIED_NOTE_ID = ElementId("P1-pg2-m1-v1-e1")
REST_ID = ElementId("P1-pg2-m1-v1-e2")
F_SHARP_4 = Pitch(step=Step.F, alteration=1, octave=4)
HALF = Duration(note_value=NoteValue.HALF)
NOTE_BOX = BoundingBox(x0=0.5, y0=0.5, x1=0.6, y1=0.7)


def unsure_provenance() -> Provenance:
    alternative = AlternativeReading(
        reading=NoteReading(pitch=F_SHARP_4, duration=QUARTER), confidence=0.3
    )
    return Provenance(
        page_number=2,
        bounding_box=NOTE_BOX,
        confidence=0.4,
        alternative_readings=(alternative,),
    )


def tied_note() -> Note:
    return Note(
        element_id=TIED_NOTE_ID,
        pitch=MIDDLE_C,
        duration=QUARTER,
        tied_to_next=True,
        provenance=unsure_provenance(),
    )


def rest() -> Rest:
    return Rest(element_id=REST_ID, duration=QUARTER, provenance=unsure_provenance())


def measure_to_edit() -> Measure:
    return Measure(
        element_id=MEASURE_ID,
        index=0,
        printed_key_signature=KeySignature(fifths=1),
        printed_clefs=(
            StaffClef(staff_number=1, clef=Clef.TREBLE),
            StaffClef(staff_number=2, clef=Clef.BASS),
        ),
        voices=(Voice(voice_number=1, events=(tied_note(), rest())),),
        provenance=unsure_provenance(),
    )


def score_to_edit() -> Score:
    """Two parts, so edits must change only their target, also across parts."""
    first_part = Part(element_id=ElementId("P1"), name="Soprano", measures=(measure_to_edit(),))
    untouched_measure = sample_measure(element_id="P2-pg2-m1", index=0)
    second_part = Part(element_id=ElementId("P2"), name="Alto", measures=(untouched_measure,))
    return Score(title="Song", parts=(first_part, second_part))


def first_measure(score: Score) -> Measure:
    return score.parts[0].measures[0]


def events_of_first_measure(score: Score) -> tuple[Note | Rest, ...]:
    events = first_measure(score).voices[0].events
    return tuple(event for event in events if not isinstance(event, Chord))


def test_replace_event_with_note_reading_keeps_id_page_and_box() -> None:
    edit = ReplaceEvent(
        element_id=TIED_NOTE_ID, replacement=NoteReading(pitch=F_SHARP_4, duration=HALF)
    )

    edited_score = apply_score_edit(score=score_to_edit(), edit=edit)

    expected_note = Note(
        element_id=TIED_NOTE_ID,
        pitch=F_SHARP_4,
        duration=HALF,
        tied_to_next=False,
        provenance=Provenance(page_number=2, bounding_box=NOTE_BOX, confidence=1.0),
    )
    assert events_of_first_measure(edited_score) == (expected_note, rest())


def test_replace_event_turns_note_into_rest_with_the_same_id() -> None:
    edit = ReplaceEvent(
        element_id=TIED_NOTE_ID,
        replacement=RestReading(duration=HALF, is_full_measure=True),
    )

    edited_score = apply_score_edit(score=score_to_edit(), edit=edit)

    expected_rest = Rest(
        element_id=TIED_NOTE_ID,
        duration=HALF,
        is_full_measure=True,
        provenance=Provenance(page_number=2, bounding_box=NOTE_BOX, confidence=1.0),
    )
    assert events_of_first_measure(edited_score)[0] == expected_rest


def test_replace_event_drops_the_alternatives_of_the_old_reading() -> None:
    edit = ReplaceEvent(
        element_id=REST_ID, replacement=NoteReading(pitch=MIDDLE_C, duration=QUARTER)
    )

    edited_score = apply_score_edit(score=score_to_edit(), edit=edit)

    assert events_of_first_measure(edited_score)[1].provenance.alternative_readings == ()


def test_replace_event_keeps_the_system_and_origin_of_the_old_reading() -> None:
    padded_rest = Rest(
        element_id=REST_ID,
        duration=QUARTER,
        provenance=Provenance(
            page_number=2,
            bounding_box=NOTE_BOX,
            confidence=1.0,
            system_number=2,
            origin=ProvenanceOrigin.PADDED,
        ),
    )
    measure = replace(measure_to_edit(), voices=(Voice(voice_number=1, events=(padded_rest,)),))
    part = Part(element_id=ElementId("P1"), name="Soprano", measures=(measure,))
    edit = ReplaceEvent(
        element_id=REST_ID, replacement=NoteReading(pitch=MIDDLE_C, duration=QUARTER)
    )

    edited_score = apply_score_edit(score=Score(parts=(part,)), edit=edit)

    new_provenance = events_of_first_measure(edited_score)[0].provenance
    assert new_provenance.system_number == 2
    assert new_provenance.origin == ProvenanceOrigin.PADDED


def test_remove_tie_unties_the_note_and_changes_nothing_else() -> None:
    edited_score = apply_score_edit(score=score_to_edit(), edit=RemoveTie(element_id=TIED_NOTE_ID))

    untied_note = replace(tied_note(), tied_to_next=False)
    expected_measure = replace(
        measure_to_edit(), voices=(Voice(voice_number=1, events=(untied_note, rest())),)
    )
    assert first_measure(edited_score) == expected_measure
    assert edited_score.parts[1] == score_to_edit().parts[1]


def test_set_printed_key_signature_replaces_the_printed_one() -> None:
    edit = SetPrintedKeySignature(element_id=MEASURE_ID, key_signature=KeySignature(fifths=-2))

    edited_score = apply_score_edit(score=score_to_edit(), edit=edit)

    assert first_measure(edited_score).printed_key_signature == KeySignature(fifths=-2)


def test_set_printed_key_signature_to_none_removes_it() -> None:
    edit = SetPrintedKeySignature(element_id=MEASURE_ID, key_signature=None)

    edited_score = apply_score_edit(score=score_to_edit(), edit=edit)

    assert first_measure(edited_score).printed_key_signature is None


def test_set_printed_clef_replaces_only_the_clef_on_its_staff() -> None:
    edit = SetPrintedClef(element_id=MEASURE_ID, staff_number=2, clef=Clef.TENOR)

    edited_score = apply_score_edit(score=score_to_edit(), edit=edit)

    assert first_measure(edited_score).printed_clefs == (
        StaffClef(staff_number=1, clef=Clef.TREBLE),
        StaffClef(staff_number=2, clef=Clef.TENOR),
    )


def test_set_printed_clef_to_none_removes_only_the_clef_on_its_staff() -> None:
    edit = SetPrintedClef(element_id=MEASURE_ID, staff_number=1, clef=None)

    edited_score = apply_score_edit(score=score_to_edit(), edit=edit)

    assert first_measure(edited_score).printed_clefs == (StaffClef(staff_number=2, clef=Clef.BASS),)


def test_set_printed_clef_adds_a_clef_in_staff_order() -> None:
    measure_with_bass_clef_only = sample_measure(element_id="P1-pg1-m1", index=0)
    measure_with_bass_clef_only = replace(
        measure_with_bass_clef_only, printed_clefs=(StaffClef(staff_number=2, clef=Clef.BASS),)
    )
    part = Part(element_id=ElementId("P1"), name="Piano", measures=(measure_with_bass_clef_only,))
    edit = SetPrintedClef(
        element_id=element_id_from_text("P1-pg1-m1"), staff_number=1, clef=Clef.TREBLE
    )

    edited_score = apply_score_edit(score=Score(parts=(part,)), edit=edit)

    assert first_measure(edited_score).printed_clefs == (
        StaffClef(staff_number=1, clef=Clef.TREBLE),
        StaffClef(staff_number=2, clef=Clef.BASS),
    )


def test_apply_suggested_fix_applies_all_edits_in_order() -> None:
    fix = SuggestedFix(
        description="Change to F#4, half, then remove the tie",
        edits=(
            ReplaceEvent(
                element_id=TIED_NOTE_ID,
                replacement=NoteReading(pitch=F_SHARP_4, duration=HALF, tied_to_next=True),
            ),
            RemoveTie(element_id=TIED_NOTE_ID),
        ),
    )

    edited_score = apply_suggested_fix(score=score_to_edit(), fix=fix)

    edited_note = events_of_first_measure(edited_score)[0]
    assert isinstance(edited_note, Note)
    assert (edited_note.pitch, edited_note.duration, edited_note.tied_to_next) == (
        F_SHARP_4,
        HALF,
        False,
    )


def test_apply_suggested_fix_leaves_the_original_score_unchanged() -> None:
    original_score = score_to_edit()
    fix = SuggestedFix(description="Remove the tie", edits=(RemoveTie(element_id=TIED_NOTE_ID),))

    apply_suggested_fix(score=original_score, fix=fix)

    assert original_score == score_to_edit()


def test_apply_suggested_fix_keeps_title_and_composer() -> None:
    fix = SuggestedFix(description="Remove the tie", edits=(RemoveTie(element_id=TIED_NOTE_ID),))

    edited_score = apply_suggested_fix(score=score_to_edit(), fix=fix)

    assert edited_score.title == "Song"


def test_apply_suggested_fix_keeps_the_date() -> None:
    dated_score = replace(score_to_edit(), date_text="Ostern 1891")
    fix = SuggestedFix(description="Remove the tie", edits=(RemoveTie(element_id=TIED_NOTE_ID),))

    edited_score = apply_suggested_fix(score=dated_score, fix=fix)

    assert edited_score.date_text == "Ostern 1891"


def test_event_edit_on_unknown_id_is_stale() -> None:
    with pytest.raises(StaleEditError, match="no note or rest"):
        apply_score_edit(score=score_to_edit(), edit=RemoveTie(element_id=ElementId("P9-x")))


def test_event_edit_on_a_measure_id_is_stale() -> None:
    with pytest.raises(StaleEditError, match="no note or rest"):
        apply_score_edit(score=score_to_edit(), edit=RemoveTie(element_id=MEASURE_ID))


def test_measure_edit_on_an_event_id_is_stale() -> None:
    edit = SetPrintedKeySignature(element_id=TIED_NOTE_ID, key_signature=None)

    with pytest.raises(StaleEditError, match="no measure"):
        apply_score_edit(score=score_to_edit(), edit=edit)


def test_clef_edit_on_unknown_measure_is_stale() -> None:
    edit = SetPrintedClef(element_id=ElementId("P1-pg9-m1"), clef=None)

    with pytest.raises(StaleEditError, match="no measure"):
        apply_score_edit(score=score_to_edit(), edit=edit)


def test_remove_tie_on_a_rest_is_stale() -> None:
    with pytest.raises(StaleEditError, match="rest"):
        apply_score_edit(score=score_to_edit(), edit=RemoveTie(element_id=REST_ID))


def test_fix_with_a_stale_second_edit_raises() -> None:
    fix = SuggestedFix(
        description="Remove two ties",
        edits=(RemoveTie(element_id=TIED_NOTE_ID), RemoveTie(element_id=ElementId("Gone"))),
    )

    with pytest.raises(StaleEditError):
        apply_suggested_fix(score=score_to_edit(), fix=fix)


def test_an_edit_reuses_the_parts_it_does_not_change() -> None:
    score = score_to_edit()

    edited_score = apply_score_edit(score=score, edit=RemoveTie(element_id=TIED_NOTE_ID))

    edited_part, untouched_part = edited_score.parts
    assert edited_part is not score.parts[0]
    assert untouched_part is score.parts[1]

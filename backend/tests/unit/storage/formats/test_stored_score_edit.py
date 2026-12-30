import json
from fractions import Fraction

import pytest

from app.domain.review.model.edits.bar_edit_types import SetPrintedClef, SetPrintedKeySignature
from app.domain.review.model.edits.note_edit_types import (
    AddChordNote,
    AppendRest,
    InsertEvent,
    RemoveChordNote,
    RemoveEvent,
    RemoveTie,
    ReplaceEvent,
)
from app.domain.review.model.edits.score_edit import ScoreEdit
from app.domain.review.model.edits.sign_edit_types import SetWords
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import NoteReading, RestReading
from app.domain.score.basics.signatures import Clef, KeySignature
from app.domain.score.marks.directions import DirectionPlace
from app.domain.shared.validation import InvalidDomainValueError
from app.storage.formats.stored_score import UnsupportedScoreFormatError
from app.storage.formats.stored_score_edit import (
    edits_from_stored_accepted_edits,
    stored_accepted_edits_from_edits,
    stored_accepted_edits_from_json,
)

NOTE_ID = ElementId("P1-pg1-m1-v1-e1")
MEASURE_ID = ElementId("P1-pg1-m1")
QUARTER = Duration(note_value=NoteValue.QUARTER)
EVERY_EDIT_KIND: tuple[ScoreEdit, ...] = (
    ReplaceEvent(
        element_id=NOTE_ID,
        replacement=NoteReading(
            pitch=Pitch(step=Step.F, alteration=1, octave=4), duration=QUARTER, tied_to_next=False
        ),
    ),
    ReplaceEvent(element_id=NOTE_ID, replacement=RestReading(duration=QUARTER)),
    RemoveTie(element_id=NOTE_ID),
    SetPrintedKeySignature(element_id=MEASURE_ID, key_signature=KeySignature(fifths=-2)),
    SetPrintedKeySignature(element_id=MEASURE_ID, key_signature=None),
    SetPrintedClef(element_id=MEASURE_ID, staff_number=2, clef=Clef.BASS),
    SetPrintedClef(element_id=MEASURE_ID, clef=None),
    InsertEvent(
        element_id=MEASURE_ID,
        voice_number=1,
        event_id=ElementId("P1-pg1-m1-v1-e9"),
        previous_element_id=NOTE_ID,
        content=RestReading(duration=QUARTER),
    ),
    InsertEvent(
        element_id=MEASURE_ID,
        voice_number=1,
        event_id=ElementId("P1-pg1-m1-v1-e9"),
        previous_element_id=None,
        content=NoteReading(
            pitch=Pitch(step=Step.F, alteration=0, octave=4), duration=QUARTER, tied_to_next=True
        ),
    ),
)

# The stored format of a remove-tie edit. If this test fails, the stored format changed: add the
# new field with a default, or raise CURRENT_SCORE_FORMAT_VERSION and write an upgrade.
REMOVE_TIE_JSON: dict[str, object] = {
    "format_version": 2,
    "edits": [{"kind": "remove_tie", "element_id": "P1-pg1-m1-v1-e1"}],
}


def test_every_edit_kind_survives_the_way_through_json() -> None:
    stored_accepted_edits = stored_accepted_edits_from_edits(EVERY_EDIT_KIND)
    json_text = stored_accepted_edits.model_dump_json()

    edits = edits_from_stored_accepted_edits(stored_accepted_edits_from_json(json_text))

    assert edits == EVERY_EDIT_KIND


def test_words_survive_the_way_through_json() -> None:
    place = DirectionPlace(offset=Fraction(1, 4), staff_number=1)
    words = SetWords(element_id=NOTE_ID, measure_id=MEASURE_ID, place=place, words="rit.")
    json_text = stored_accepted_edits_from_edits((words,)).model_dump_json()

    edits = edits_from_stored_accepted_edits(stored_accepted_edits_from_json(json_text))

    assert edits == (words,)


def test_stored_format_of_a_remove_tie_edit_is_pinned() -> None:
    stored_accepted_edits = stored_accepted_edits_from_edits((RemoveTie(element_id=NOTE_ID),))

    assert json.loads(stored_accepted_edits.model_dump_json()) == REMOVE_TIE_JSON


def test_edits_json_of_another_format_version_is_refused() -> None:
    json_text = json.dumps({**REMOVE_TIE_JSON, "format_version": 3})

    with pytest.raises(UnsupportedScoreFormatError):
        stored_accepted_edits_from_json(json_text)


def test_stored_edit_with_a_malformed_element_id_is_refused() -> None:
    json_text = json.dumps(
        {"format_version": 1, "edits": [{"kind": "remove_tie", "element_id": "not an id"}]}
    )
    stored_accepted_edits = stored_accepted_edits_from_json(json_text)

    with pytest.raises(InvalidDomainValueError):
        edits_from_stored_accepted_edits(stored_accepted_edits)


def test_edits_json_of_format_1_still_reads() -> None:
    json_text = json.dumps({**REMOVE_TIE_JSON, "format_version": 1})

    edits = edits_from_stored_accepted_edits(stored_accepted_edits_from_json(json_text))

    assert edits == (RemoveTie(element_id=NOTE_ID),)


def test_duration_fix_edits_survive_the_way_through_json() -> None:
    edits_of_duration_fixes: tuple[ScoreEdit, ...] = (
        AppendRest(
            element_id=MEASURE_ID,
            voice_number=1,
            rest_id=ElementId("P1-pg1-m1-v1-fix1"),
            duration=QUARTER,
        ),
        RemoveEvent(element_id=NOTE_ID),
        RemoveChordNote(element_id=NOTE_ID),
        AddChordNote(
            element_id=NOTE_ID, note_id=NOTE_ID, pitch=Pitch(step=Step.E, alteration=0, octave=4)
        ),
    )
    json_text = stored_accepted_edits_from_edits(edits_of_duration_fixes).model_dump_json()

    edits = edits_from_stored_accepted_edits(stored_accepted_edits_from_json(json_text))

    assert edits == edits_of_duration_fixes

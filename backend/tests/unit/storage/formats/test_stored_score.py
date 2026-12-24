import json
from dataclasses import replace
from typing import get_args

import pytest
from pydantic import ValidationError

from app.domain.score.basics.duration import Duration, NoteValue, TupletRatio
from app.domain.score.basics.element_id import ElementId
from app.domain.score.basics.provenance import ProvenanceOrigin
from app.domain.score.marks.closing_bar_line import ClosingBarLine
from app.domain.score.marks.jumps import JumpInstruction, JumpMarks
from app.domain.score.marks.repeats import RepeatMarks
from app.domain.score.model.events import Rest
from app.domain.score.model.measure import Voice
from app.domain.shared.validation import InvalidDomainValueError
from app.storage.formats.stored_elements import StoredChord
from app.storage.formats.stored_score import (
    CURRENT_SCORE_FORMAT_VERSION,
    READABLE_SCORE_FORMAT_VERSIONS,
    ReadableScoreFormatVersion,
    UnsupportedScoreFormatError,
    stored_score_from_json,
)
from app.storage.formats.stored_score_conversion import (
    stored_chord_from_chord,
    stored_duration_from_duration,
    stored_score_from_score,
)
from app.storage.formats.stored_score_loading import (
    chord_from_stored_chord,
    duration_from_stored_duration,
    score_from_stored_score,
)
from tests.support.sample_scores import (
    score_with_every_field,
    score_with_v2_fields,
    score_with_voice_and_instrument,
    smallest_score,
    two_note_chord,
)

# The stored format of `smallest_score()`. If this test fails, the stored format changed: add
# the new field with a default, or raise CURRENT_SCORE_FORMAT_VERSION and write an upgrade.
SMALLEST_SCORE_JSON: dict[str, object] = {
    "format_version": 2,
    "title": None,
    "composer": None,
    "parts": [
        {
            "element_id": "P1",
            "name": "Melody",
            "measures": [
                {
                    "element_id": "P1-pg1-m1",
                    "index": 0,
                    "printed_number": None,
                    "printed_time_signature": None,
                    "printed_key_signature": None,
                    "printed_clefs": [],
                    "voices": [
                        {
                            "voice_number": 1,
                            "staff_number": 1,
                            "events": [
                                {
                                    "kind": "rest",
                                    "element_id": "P1-pg1-m1-v1-e1",
                                    "duration": {"note_value": "quarter", "dots": 0},
                                    "is_full_measure": False,
                                    "provenance": {
                                        "page_number": 1,
                                        "bounding_box": {
                                            "x0": 0.125,
                                            "y0": 0.25,
                                            "x1": 0.375,
                                            "y1": 0.5,
                                        },
                                        "confidence": 0.5,
                                        "alternative_readings": [],
                                    },
                                }
                            ],
                        }
                    ],
                    "provenance": {
                        "page_number": 1,
                        "bounding_box": {"x0": 0.125, "y0": 0.25, "x1": 0.375, "y1": 0.5},
                        "confidence": 0.5,
                        "alternative_readings": [],
                    },
                }
            ],
        }
    ],
}


def _json_of_smallest_score_with(**changes: object) -> str:
    stored_json = dict(SMALLEST_SCORE_JSON)
    stored_json.update(changes)
    return json.dumps(stored_json)


def test_score_survives_conversion_to_stored_score_and_back() -> None:
    score = score_with_every_field()

    stored_score = stored_score_from_score(score)

    assert score_from_stored_score(stored_score) == score


def test_score_survives_a_round_trip_through_json() -> None:
    score = score_with_every_field()
    json_text = stored_score_from_score(score).model_dump_json()

    stored_score = stored_score_from_json(json_text)

    assert score_from_stored_score(stored_score) == score


def test_stored_score_carries_the_current_format_version() -> None:
    stored_score = stored_score_from_score(smallest_score())

    assert stored_score.format_version == CURRENT_SCORE_FORMAT_VERSION


def test_stored_json_format_is_pinned() -> None:
    json_text = stored_score_from_score(smallest_score()).model_dump_json()

    assert json.loads(json_text) == SMALLEST_SCORE_JSON


def test_pinned_json_reads_back_as_the_score() -> None:
    stored_score = stored_score_from_json(json.dumps(SMALLEST_SCORE_JSON))

    assert score_from_stored_score(stored_score) == smallest_score()


def test_score_with_v2_fields_survives_a_round_trip_through_json() -> None:
    score = score_with_v2_fields()
    json_text = stored_score_from_score(score).model_dump_json()

    stored_score = stored_score_from_json(json_text)

    assert score_from_stored_score(stored_score) == score


def test_v2_fields_are_stored_when_set() -> None:
    json_text = stored_score_from_score(score_with_v2_fields()).model_dump_json()

    stored_json = json.loads(json_text)
    first_measure, padded_measure = stored_json["parts"][0]["measures"]
    assert stored_json["format_version"] == 2
    assert stored_json["date_text"] == "Ostern 1891"
    assert first_measure["provenance"]["system_number"] == 1
    assert "origin" not in first_measure["provenance"]
    assert padded_measure["provenance"]["system_number"] == 2
    assert padded_measure["provenance"]["origin"] == "padded"


def test_voice_type_and_instrument_survive_a_round_trip_through_json() -> None:
    score = score_with_voice_and_instrument()
    json_text = stored_score_from_score(score).model_dump_json()

    stored_score = stored_score_from_json(json_text)

    assert score_from_stored_score(stored_score) == score


def test_voice_type_and_instrument_are_stored_only_when_set() -> None:
    json_text = stored_score_from_score(score_with_voice_and_instrument()).model_dump_json()

    stored_json = json.loads(json_text)
    soprano, organ = stored_json["parts"]
    assert stored_json["format_version"] == 2
    assert soprano["voice_type"] == "soprano"
    assert "instrument" not in soprano
    assert organ["instrument"] == "organ"
    assert "voice_type" not in organ


def test_unknown_instrument_is_rejected() -> None:
    json_text = stored_score_from_score(score_with_voice_and_instrument()).model_dump_json()
    stored_json = json.loads(json_text)
    stored_json["parts"][1]["instrument"] = "kazoo"

    with pytest.raises(ValidationError, match="instrument"):
        stored_score_from_json(json.dumps(stored_json))


def test_unknown_origin_is_rejected() -> None:
    stored_json = json.loads(stored_score_from_score(score_with_v2_fields()).model_dump_json())
    padded_measure = stored_json["parts"][0]["measures"][1]
    padded_measure["provenance"]["origin"] = "guessed"

    with pytest.raises(ValidationError, match="origin"):
        stored_score_from_json(json.dumps(stored_json))


def test_unknown_format_version_is_rejected_before_the_rest_is_read() -> None:
    json_text = json.dumps({"format_version": 3, "something": "new"})

    with pytest.raises(UnsupportedScoreFormatError, match="format 3"):
        stored_score_from_json(json_text)


def test_format_1_json_still_reads_as_the_score() -> None:
    json_text = _json_of_smallest_score_with(format_version=1)

    stored_score = stored_score_from_json(json_text)

    assert score_from_stored_score(stored_score) == smallest_score()


def test_implied_by_layout_origin_survives_a_round_trip_through_json() -> None:
    score = score_with_v2_fields()
    part = score.parts[0]
    read_measure, padded_measure = part.measures
    implied_provenance = replace(
        padded_measure.provenance, origin=ProvenanceOrigin.IMPLIED_BY_LAYOUT
    )
    implied_measure = replace(padded_measure, provenance=implied_provenance)
    implied_part = replace(part, measures=(read_measure, implied_measure))
    implied_score = replace(score, parts=(implied_part,))
    json_text = stored_score_from_score(implied_score).model_dump_json()

    stored_score = stored_score_from_json(json_text)

    assert score_from_stored_score(stored_score) == implied_score


def test_readable_format_type_lists_the_readable_versions() -> None:
    assert get_args(ReadableScoreFormatVersion.__value__) == READABLE_SCORE_FORMAT_VERSIONS


def test_chord_survives_a_round_trip_through_json() -> None:
    chord = two_note_chord()
    json_text = stored_chord_from_chord(chord).model_dump_json()

    stored_chord = StoredChord.model_validate_json(json_text)

    assert chord_from_stored_chord(stored_chord) == chord
    assert json.loads(json_text)["kind"] == "chord"


def test_json_without_format_version_is_rejected() -> None:
    stored_json = dict(SMALLEST_SCORE_JSON)
    del stored_json["format_version"]

    with pytest.raises(ValidationError):
        stored_score_from_json(json.dumps(stored_json))


def test_unknown_field_is_rejected() -> None:
    json_text = _json_of_smallest_score_with(subtitle="Etude")

    with pytest.raises(ValidationError):
        stored_score_from_json(json_text)


def test_values_are_not_coerced_from_other_types() -> None:
    json_text = _json_of_smallest_score_with(title=12)

    with pytest.raises(ValidationError):
        stored_score_from_json(json_text)


def test_stored_score_that_breaks_a_score_invariant_is_rejected_on_conversion() -> None:
    json_text = _json_of_smallest_score_with(parts=[])
    stored_score = stored_score_from_json(json_text)

    with pytest.raises(InvalidDomainValueError):
        score_from_stored_score(stored_score)


def test_malformed_element_id_is_rejected_on_conversion() -> None:
    stored_score = stored_score_from_score(smallest_score())
    renamed_part = stored_score.parts[0].model_copy(update={"element_id": "1 bad id"})
    broken_score = stored_score.model_copy(update={"parts": (renamed_part,)})

    with pytest.raises(InvalidDomainValueError):
        score_from_stored_score(broken_score)


def test_shared_staff_link_survives_a_round_trip_through_json() -> None:
    (part,) = smallest_score().parts
    measures = tuple(
        replace(measure, element_id=ElementId("P2-m1"), voices=(Voice(voice_number=1, events=()),))
        for measure in part.measures[:1]
    )
    partner = replace(
        part, element_id=ElementId("P2"), shares_staff_with=part.element_id, measures=measures
    )
    linked_part = replace(part, measures=part.measures[:1], shares_staff_with=partner.element_id)
    score = replace(smallest_score(), parts=(linked_part, partner))

    stored_score = stored_score_from_json(stored_score_from_score(score).model_dump_json())

    assert score_from_stored_score(stored_score) == score


def test_a_tuplet_is_stored_only_when_set() -> None:
    triplet = TupletRatio(actual_notes=3, normal_notes=2)
    duration = Duration(note_value=NoteValue.EIGHTH, tuplet=triplet)

    stored_duration = stored_duration_from_duration(duration)
    plain_duration = stored_duration_from_duration(Duration(note_value=NoteValue.EIGHTH))

    assert duration_from_stored_duration(stored_duration) == duration
    assert "tuplet" not in plain_duration.model_dump_json()


def test_repeat_marks_are_stored_only_when_set() -> None:
    score = smallest_score()
    [part] = score.parts
    marks = RepeatMarks(starts_repeat=True, ending_numbers=(1, 2))
    measure = replace(part.measures[0], repeat_marks=marks)
    marked_score = replace(score, parts=(replace(part, measures=(measure, *part.measures[1:])),))

    stored = stored_score_from_score(marked_score)

    assert score_from_stored_score(stored) == marked_score
    assert "repeat_marks" not in stored_score_from_score(score).model_dump_json()


def test_a_closing_bar_line_is_stored_only_when_set() -> None:
    score = smallest_score()
    [part] = score.parts
    measure = replace(part.measures[0], closing_bar_line=ClosingBarLine.FINAL)
    marked_score = replace(score, parts=(replace(part, measures=(measure, *part.measures[1:])),))

    stored = stored_score_from_score(marked_score)

    assert score_from_stored_score(stored) == marked_score
    assert "closing_bar_line" not in stored_score_from_score(score).model_dump_json()


def test_jump_marks_are_stored_only_when_set() -> None:
    score = smallest_score()
    [part] = score.parts
    marks = JumpMarks(has_segno=True, jump=JumpInstruction.DAL_SEGNO_AL_FINE)
    measure = replace(part.measures[0], jump_marks=marks)
    marked_score = replace(score, parts=(replace(part, measures=(measure, *part.measures[1:])),))

    stored = stored_score_from_score(marked_score)

    assert score_from_stored_score(stored) == marked_score
    assert "jump_marks" not in stored_score_from_score(score).model_dump_json()


def test_a_fermata_on_a_rest_is_stored_only_when_set() -> None:
    score = smallest_score()
    rest = Rest(
        element_id=ElementId("P1-pg1-m1-v1-e1"),
        duration=Duration(note_value=NoteValue.WHOLE),
        has_fermata=True,
        provenance=score.parts[0].measures[0].provenance,
    )
    [part] = score.parts
    [voice] = part.measures[0].voices
    measure = replace(part.measures[0], voices=(replace(voice, events=(rest,)),))
    marked_score = replace(score, parts=(replace(part, measures=(measure, *part.measures[1:])),))

    stored = stored_score_from_score(marked_score)

    assert score_from_stored_score(stored) == marked_score
    assert "has_fermata" not in stored_score_from_score(score).model_dump_json()

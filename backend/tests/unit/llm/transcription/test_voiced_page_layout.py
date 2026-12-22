import pytest
from pydantic import JsonValue

from app.domain.assembly.measure_columns import PADDED_MEASURE_CONFIDENCE
from app.domain.score.events import Chord
from app.domain.score.provenance import BoundingBox, ProvenanceOrigin
from app.domain.sheet.pages import MultiStaffPage
from app.domain.validation import InvalidDomainValueError
from app.llm.transcription import marked_page_conversion
from app.llm.transcription.marked_output_schema import MarkedPageOutput
from app.llm.transcription.marked_page_conversion import require_marked_output_converts
from app.llm.transcription.output_schema import BoundingBoxOutput
from app.llm.transcription.page_conversion import UnconvertibleAiOutputError
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    page_from_output,
    sample_measure_output,
    sample_multi_staff_page_output,
    sample_note_output,
    sample_rest_output,
    sample_staff_output,
    validated,
)
from tests.unit.llm.transcription.sample_voiced_outputs import validated_marked


def measures_of_one_note(count: int) -> list[JsonValue]:
    return [sample_measure_output(events=[sample_note_output()]) for _ in range(count)]


def two_systems_of_two_staves(*, measure_counts: tuple[int, int, int, int]) -> JsonObject:
    """Systems 1 and 2 with staves 1 and 2 each, holding the given numbers of measures."""
    positions = [(1, 1), (1, 2), (2, 1), (2, 2)]
    staves: list[JsonValue] = [
        sample_staff_output(
            system_number=system_number,
            staff_number=staff_number,
            measures=measures_of_one_note(measure_count),
        )
        for (system_number, staff_number), measure_count in zip(
            positions, measure_counts, strict=True
        )
    ]
    return sample_multi_staff_page_output(staves=staves)


def test_systems_and_staves_come_from_the_output_in_order() -> None:
    page_output = two_systems_of_two_staves(measure_counts=(1, 1, 1, 1))
    staves = page_output["staves"]
    assert isinstance(staves, list)
    page_output["staves"] = list(reversed(staves))

    page = page_from_output(output=validated(page_output), page_number=3)

    assert page.page_number == 3
    assert [system.system_number for system in page.systems] == [1, 2]
    assert [staff.staff_number for staff in page.systems[1].staves] == [1, 2]


def test_page_without_staves_has_no_systems() -> None:
    output = validated(sample_multi_staff_page_output(staves=[]))

    page = page_from_output(output=output, page_number=1)

    assert page.systems == ()


def test_measure_ids_count_columns_across_systems_with_the_staff_as_part() -> None:
    output = validated(two_systems_of_two_staves(measure_counts=(2, 2, 1, 1)))

    page = page_from_output(output=output, page_number=3)

    measure_ids = [
        [measure.element_id for measure in staff.measures]
        for system in page.systems
        for staff in system.staves
    ]
    assert measure_ids == [
        ["P1-pg3-m1", "P1-pg3-m2"],
        ["P2-pg3-m1", "P2-pg3-m2"],
        ["P1-pg3-m3"],
        ["P2-pg3-m3"],
    ]


def test_event_ids_follow_the_measure_column() -> None:
    output = validated(two_systems_of_two_staves(measure_counts=(1, 1, 1, 1)))

    page = page_from_output(output=output, page_number=3)

    event = page.systems[1].staves[1].measures[0].voices[0].events[0]
    assert not isinstance(event, Chord)
    assert event.element_id == "P2-pg3-m2-v1-e1"


def test_shorter_staff_is_padded_at_its_end_in_its_system() -> None:
    output = validated(two_systems_of_two_staves(measure_counts=(3, 1, 1, 1)))

    page = page_from_output(output=output, page_number=2)

    short_staff = page.systems[0].staves[1]
    assert [measure.element_id for measure in short_staff.measures] == [
        "P2-pg2-m1",
        "P2-pg2-m2",
        "P2-pg2-m3",
    ]
    origins = [measure.provenance.origin for measure in short_staff.measures]
    assert origins == [ProvenanceOrigin.READ, ProvenanceOrigin.PADDED, ProvenanceOrigin.PADDED]
    assert page.systems[1].staves[0].measures[0].element_id == "P1-pg2-m4"


def measure_in_box(box: BoundingBox) -> JsonObject:
    measure = sample_measure_output(events=[sample_note_output()])
    measure["box"] = {"x0": box.x0, "y0": box.y0, "x1": box.x1, "y1": box.y1}
    return measure


def test_padded_measure_is_empty_in_its_column_at_the_staff_height() -> None:
    staves: list[JsonValue] = [
        sample_staff_output(
            system_number=1,
            staff_number=1,
            measures=[
                measure_in_box(BoundingBox(x0=0.1, y0=0.1, x1=0.4, y1=0.2)),
                measure_in_box(BoundingBox(x0=0.4, y0=0.1, x1=0.7, y1=0.2)),
            ],
        ),
        sample_staff_output(
            system_number=1,
            staff_number=2,
            measures=[measure_in_box(BoundingBox(x0=0.1, y0=0.3, x1=0.4, y1=0.4))],
        ),
    ]
    output = validated(sample_multi_staff_page_output(staves=staves))

    page = page_from_output(output=output, page_number=2)

    padded_measure = page.systems[0].staves[1].measures[1]
    assert len(padded_measure.voices) == 1
    assert padded_measure.voices[0].events == ()
    assert padded_measure.printed_clefs == ()
    assert padded_measure.provenance.bounding_box == BoundingBox(x0=0.4, y0=0.3, x1=0.7, y1=0.4)
    assert padded_measure.provenance.confidence == PADDED_MEASURE_CONFIDENCE
    assert padded_measure.provenance.system_number == 1


def test_staff_without_measures_is_padded_with_the_column_box() -> None:
    staves: list[JsonValue] = [
        sample_staff_output(
            system_number=1,
            staff_number=1,
            measures=[measure_in_box(BoundingBox(x0=0.1, y0=0.1, x1=0.4, y1=0.2))],
        ),
        sample_staff_output(system_number=1, staff_number=2, measures=[]),
    ]
    output = validated(sample_multi_staff_page_output(staves=staves))

    page = page_from_output(output=output, page_number=1)

    padded_measure = page.systems[0].staves[1].measures[0]
    assert padded_measure.provenance.bounding_box == BoundingBox(x0=0.1, y0=0.1, x1=0.4, y1=0.2)
    assert padded_measure.provenance.origin == ProvenanceOrigin.PADDED


def test_measures_and_events_know_their_system() -> None:
    output = validated(two_systems_of_two_staves(measure_counts=(1, 1, 1, 1)))

    page = page_from_output(output=output, page_number=1)

    measure = page.systems[1].staves[0].measures[0]
    assert measure.provenance.system_number == 2
    assert measure.provenance.origin == ProvenanceOrigin.READ
    event = measure.voices[0].events[0]
    assert not isinstance(event, Chord)
    assert event.provenance.system_number == 2


def test_multi_measure_rest_fills_columns_before_padding() -> None:
    full_measure_rest = sample_rest_output()
    full_measure_rest["is_full_measure"] = True
    rest_measure = sample_measure_output(events=[full_measure_rest])
    rest_measure["multi_measure_rest_count"] = 3
    staves: list[JsonValue] = [
        sample_staff_output(system_number=1, staff_number=1, measures=[rest_measure]),
        sample_staff_output(system_number=1, staff_number=2, measures=measures_of_one_note(2)),
    ]
    output = validated(sample_multi_staff_page_output(staves=staves))

    page = page_from_output(output=output, page_number=1)

    rest_staff, note_staff = page.systems[0].staves
    assert [measure.element_id for measure in rest_staff.measures] == [
        "P1-pg1-m1",
        "P1-pg1-m2",
        "P1-pg1-m3",
    ]
    assert [measure.provenance.origin for measure in rest_staff.measures] == [
        ProvenanceOrigin.READ
    ] * 3
    assert [measure.element_id for measure in note_staff.measures][-1] == "P2-pg1-m3"
    assert note_staff.measures[-1].provenance.origin == ProvenanceOrigin.PADDED


def test_system_of_staves_without_measures_has_no_columns() -> None:
    output = validated(two_systems_of_two_staves(measure_counts=(0, 0, 1, 1)))

    page = page_from_output(output=output, page_number=1)

    assert page.systems[0].staves[0].measures == ()
    assert page.systems[1].staves[0].measures[0].element_id == "P1-pg1-m1"


def test_printed_texts_are_stripped_and_blank_ones_are_not_printed() -> None:
    staff = sample_staff_output(system_number=1, staff_number=1, measures=[])
    staff["part_label"] = "  Alt "
    page_output = sample_multi_staff_page_output(staves=[staff])
    page_output["title"] = " Kyrie"
    page_output["composer"] = "   "
    page_output["date_text"] = "1782"

    page = page_from_output(output=validated(page_output), page_number=1)

    assert page.metadata.title == "Kyrie"
    assert page.metadata.composer is None
    assert page.metadata.date_text == "1782"
    assert page.systems[0].staves[0].part_label == "Alt"


def test_an_output_that_matches_the_schema_converts() -> None:
    page_output = two_systems_of_two_staves(measure_counts=(2, 1, 1, 1))

    require_marked_output_converts(validated_marked(page_output))


def test_an_output_that_no_longer_validates_fails_the_check_without_its_values() -> None:
    output = validated_marked(two_systems_of_two_staves(measure_counts=(1, 1, 1, 1)))
    # Built without validation: a measure box whose left edge is right of its right edge.
    inverted_box = BoundingBoxOutput.model_construct(x0=0.75, y0=0.1, x1=0.25, y1=0.3)
    first_staff = output.staves[0]
    broken_measure = first_staff.measures[0].model_copy(update={"box": inverted_box})
    broken_staff = first_staff.model_copy(update={"measures": (broken_measure,)})
    broken_output = output.model_copy(update={"staves": (broken_staff, *output.staves[1:])})

    with pytest.raises(UnconvertibleAiOutputError) as raised:
        require_marked_output_converts(broken_output)

    assert "0.75" not in str(raised.value)
    assert raised.value.__cause__ is None


def test_an_output_the_score_model_rejects_fails_the_check_without_its_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = validated_marked(two_systems_of_two_staves(measure_counts=(1, 1, 1, 1)))

    def reject(*, output: MarkedPageOutput, page_number: int) -> MultiStaffPage:
        raise InvalidDomainValueError(f"sheet words on page {page_number} of {len(output.staves)}")

    monkeypatch.setattr(marked_page_conversion, "multi_staff_page_from_marked_output", reject)

    with pytest.raises(UnconvertibleAiOutputError) as raised:
        require_marked_output_converts(output)

    assert "sheet words" not in str(raised.value)
    assert raised.value.__cause__ is None

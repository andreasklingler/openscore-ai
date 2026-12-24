import pytest
from pydantic import JsonValue

from app.domain.score.basics.provenance import BoundingBox, ProvenanceOrigin
from app.llm.transcription.conversion.page_conversion import UnconvertibleAiOutputError
from app.llm.transcription.conversion.voiced_page_conversion import require_voiced_output_converts
from app.llm.transcription.schemas.output_schema import BoundingBoxOutput
from tests.unit.llm.transcription.sample_outputs import (
    JsonObject,
    page_from_output,
    sample_measure_output,
    sample_multi_staff_page_output,
    sample_note_output,
    sample_staff_output,
    validated,
)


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


def test_an_output_the_score_model_rejects_fails_the_check_without_its_values() -> None:
    output = validated(two_systems_of_two_staves(measure_counts=(1, 1, 1, 1)))
    # Built without validation: a measure box whose left edge is right of its right edge.
    inverted_box = BoundingBoxOutput.model_construct(x0=0.75, y0=0.1, x1=0.25, y1=0.3)
    first_staff = output.staves[0]
    broken_measure = first_staff.measures[0].model_copy(update={"box": inverted_box})
    broken_staff = first_staff.model_copy(update={"measures": (broken_measure,)})
    broken_output = output.model_copy(update={"staves": (broken_staff, *output.staves[1:])})

    with pytest.raises(UnconvertibleAiOutputError) as raised:
        require_voiced_output_converts(broken_output)

    assert "0.75" not in str(raised.value)
    assert raised.value.__cause__ is None

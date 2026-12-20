import pytest

from app.domain.score.element_id import ElementId
from app.domain.score.measure import Measure, Voice
from app.domain.score.score import Part, Score, element_ids_in_parts
from app.domain.validation import InvalidDomainValueError
from tests.unit.domain.sample_elements import (
    sample_measure,
    sample_note,
    sample_provenance,
    sample_rest,
)


def test_part_accepts_measures_indexed_from_zero_without_gaps() -> None:
    first_measure = sample_measure(element_id="P1-pg1-m1", index=0)
    second_measure = sample_measure(element_id="P1-pg1-m2", index=1)

    part = Part(element_id=ElementId("P1"), name="Melody", measures=(first_measure, second_measure))

    assert part.measures == (first_measure, second_measure)


def test_part_rejects_no_measures() -> None:
    with pytest.raises(InvalidDomainValueError, match="measures"):
        Part(element_id=ElementId("P1"), name="Melody", measures=())


def test_part_rejects_gap_in_measure_indexes() -> None:
    first_measure = sample_measure(element_id="P1-pg1-m1", index=0)
    third_measure = sample_measure(element_id="P1-pg1-m3", index=2)

    with pytest.raises(InvalidDomainValueError, match="measure indexes"):
        Part(element_id=ElementId("P1"), name="Melody", measures=(first_measure, third_measure))


def test_part_rejects_indexes_not_starting_at_zero() -> None:
    measure = sample_measure(element_id="P1-pg1-m1", index=1)

    with pytest.raises(InvalidDomainValueError, match="measure indexes"):
        Part(element_id=ElementId("P1"), name="Melody", measures=(measure,))


def test_score_has_no_title_or_composer_by_default() -> None:
    part = Part(
        element_id=ElementId("P1"),
        name="Melody",
        measures=(sample_measure(element_id="P1-pg1-m1", index=0),),
    )

    score = Score(parts=(part,))

    assert (score.title, score.composer) == (None, None)


def test_score_rejects_no_parts() -> None:
    with pytest.raises(InvalidDomainValueError, match="parts"):
        Score(parts=())


def test_score_rejects_the_same_event_id_in_two_parts() -> None:
    soprano = Part(
        element_id=ElementId("P1"),
        name="Soprano",
        measures=(sample_measure(element_id="P1-pg1-m1", index=0),),
    )
    alto_reusing_soprano_ids = Part(
        element_id=ElementId("P2"),
        name="Alto",
        measures=(sample_measure(element_id="P1-pg1-m1", index=0),),
    )

    with pytest.raises(InvalidDomainValueError, match="element ids"):
        Score(parts=(soprano, alto_reusing_soprano_ids))


def test_score_rejects_a_measure_id_equal_to_its_part_id() -> None:
    part = Part(
        element_id=ElementId("P1"),
        name="Melody",
        measures=(sample_measure(element_id="P1", index=0),),
    )

    with pytest.raises(InvalidDomainValueError, match="element ids"):
        Score(parts=(part,))


def test_element_ids_in_parts_lists_parts_measures_and_events_in_score_order() -> None:
    voice = Voice(
        voice_number=1,
        events=(sample_note("P1-pg1-m1-v1-e1"), sample_rest("P1-pg1-m1-v1-e2")),
    )
    measure = Measure(
        element_id=ElementId("P1-pg1-m1"),
        index=0,
        voices=(voice,),
        provenance=sample_provenance(),
    )
    part = Part(element_id=ElementId("P1"), name="Melody", measures=(measure,))

    element_ids = element_ids_in_parts((part,))

    assert element_ids == ["P1", "P1-pg1-m1", "P1-pg1-m1-v1-e1", "P1-pg1-m1-v1-e2"]

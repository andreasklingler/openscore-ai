import pytest

from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.instruments.voice_type import (
    VoiceType,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
    element_ids_in_parts,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.unit.domain.sample_elements import (
    sample_measure,
    sample_note,
    sample_provenance,
    sample_rest,
    sample_voice,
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


def test_part_has_no_voice_type_or_instrument_by_default() -> None:
    measure = sample_measure(element_id="P1-pg1-m1", index=0)

    part = Part(element_id=ElementId("P1"), name="Melody", measures=(measure,))

    assert (part.voice_type, part.instrument) == (None, None)


def test_part_rejects_a_voice_type_together_with_an_instrument() -> None:
    measure = sample_measure(element_id="P1-pg1-m1", index=0)

    with pytest.raises(InvalidDomainValueError, match="both a voice type and an instrument"):
        Part(
            element_id=ElementId("P1"),
            name="Bass",
            voice_type=VoiceType.BASS,
            instrument=Instrument.DOUBLE_BASS,
            measures=(measure,),
        )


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
    alto_measure_reusing_soprano_event_id = Measure(
        element_id=ElementId("P2-pg1-m1"),
        index=0,
        voices=(sample_voice("P1-pg1-m1-v1-e1"),),
        provenance=sample_provenance(),
    )
    alto = Part(
        element_id=ElementId("P2"),
        name="Alto",
        measures=(alto_measure_reusing_soprano_event_id,),
    )

    with pytest.raises(InvalidDomainValueError, match="element ids"):
        Score(parts=(soprano, alto))


def test_score_rejects_parts_with_different_measure_counts() -> None:
    soprano = Part(
        element_id=ElementId("P1"),
        name="Soprano",
        measures=(
            sample_measure(element_id="P1-pg1-m1", index=0),
            sample_measure(element_id="P1-pg1-m2", index=1),
        ),
    )
    alto = Part(
        element_id=ElementId("P2"),
        name="Alto",
        measures=(sample_measure(element_id="P2-pg1-m1", index=0),),
    )

    with pytest.raises(InvalidDomainValueError, match="same number of measures"):
        Score(parts=(soprano, alto))


def test_part_rejects_malformed_element_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        Part(
            element_id=ElementId("P_1"),
            name="Melody",
            measures=(sample_measure(element_id="P1-pg1-m1", index=0),),
        )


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

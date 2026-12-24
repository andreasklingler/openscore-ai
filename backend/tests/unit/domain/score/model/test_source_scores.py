import pytest

from app.domain.score.basics.element_id import (
    ElementId,
    element_id_in_part,
    event_id_on_voice_line,
)
from app.domain.score.model.score import (
    element_ids_in_parts,
)
from app.domain.score.model.source_scores import (
    score_as_source,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.support.sample_scores import score_with_every_field


def test_every_element_id_gets_the_source_as_prefix() -> None:
    score = score_with_every_field()

    part_sheet_score = score_as_source(score=score, source_number=2)

    expected_ids = [f"S2-{element_id}" for element_id in element_ids_in_parts(score.parts)]
    assert element_ids_in_parts(part_sheet_score.parts) == expected_ids


def test_provenance_names_the_source_and_keeps_the_page() -> None:
    part_sheet_score = score_as_source(score=score_with_every_field(), source_number=3)

    provenance = part_sheet_score.parts[0].measures[1].provenance
    assert (provenance.source_number, provenance.page_number) == (3, 2)


def test_the_full_score_is_not_a_part_sheet() -> None:
    with pytest.raises(InvalidDomainValueError):
        score_as_source(score=score_with_every_field(), source_number=1)


def test_a_part_sheet_measure_moves_to_another_part_of_the_sheet() -> None:
    moved_id = element_id_in_part(element_id=ElementId("S2-P1-pg3-m5"), part_id=ElementId("S2-P2"))

    assert moved_id == "S2-P2-pg3-m5"


def test_a_part_sheet_event_moves_to_another_voice_line() -> None:
    moved_id = event_id_on_voice_line(
        event_id=ElementId("S2-P1-pg3-m5-v1-e4"), part_id=ElementId("S2-P2"), voice_number=2
    )

    assert moved_id == "S2-P2-pg3-m5-v2-e4"

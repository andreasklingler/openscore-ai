import pytest

from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.model.element_provenance import (
    UnknownElementIdError,
    provenance_of_element,
)
from tests.support.sample_scores import score_with_every_field


def test_provenance_of_a_note_is_where_the_note_was_read() -> None:
    score = score_with_every_field()
    note_id = element_id_from_text("P2-pg1-m1-v1-e1")

    provenance = provenance_of_element(score=score, element_id=note_id)

    assert provenance is not None
    assert provenance.confidence == 0.55


def test_provenance_of_a_measure_is_where_the_measure_was_read() -> None:
    score = score_with_every_field()
    measure_id = element_id_from_text("P1-pg2-m1")

    provenance = provenance_of_element(score=score, element_id=measure_id)

    assert provenance is not None
    assert (provenance.page_number, provenance.confidence) == (2, 0.8)


def test_a_part_has_no_provenance() -> None:
    score = score_with_every_field()
    part_id = element_id_from_text("P2")

    assert provenance_of_element(score=score, element_id=part_id) is None


def test_an_id_not_in_the_score_is_a_bug() -> None:
    score = score_with_every_field()
    unknown_id = element_id_from_text("P3-pg1-m1")

    with pytest.raises(UnknownElementIdError):
        provenance_of_element(score=score, element_id=unknown_id)

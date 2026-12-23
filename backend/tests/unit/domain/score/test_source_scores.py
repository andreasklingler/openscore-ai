import pytest

from app.domain.score.score import element_ids_in_parts
from app.domain.score.source_scores import score_as_source
from app.domain.validation import InvalidDomainValueError
from tests.sample_scores import score_with_every_field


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

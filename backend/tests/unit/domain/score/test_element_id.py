import pytest

from app.domain.score.element_id import element_id_from_text
from app.domain.validation import InvalidDomainValueError


@pytest.mark.parametrize("text", ["P1", "P1-pg3-m2", "P1-pg3-m2-v1-e4", "a"])
def test_element_id_from_text_accepts_letters_digits_and_hyphens(text: str) -> None:
    element_id = element_id_from_text(text)

    assert element_id == text


@pytest.mark.parametrize(
    "text",
    ["", "1P", "-P1", "P1_pg3", "P1 pg3", "P1.pg3", "Pé1", "P1-pg3\n"],
)
def test_element_id_from_text_rejects_ids_music21_would_drop(text: str) -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        element_id_from_text(text)

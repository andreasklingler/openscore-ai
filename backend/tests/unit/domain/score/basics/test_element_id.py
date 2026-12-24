import pytest

from app.domain.score.basics.element_id import (
    element_id_from_text,
    element_id_in_part,
    event_id_on_voice_line,
    is_event_of_voice,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)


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


def test_an_element_keeps_its_place_in_another_part() -> None:
    element_id = element_id_from_text("P1-pg3-m5")

    moved_id = element_id_in_part(element_id=element_id, part_id=element_id_from_text("P2"))

    assert moved_id == "P2-pg3-m5"


@pytest.mark.parametrize(
    ("event_id", "expected_id"),
    [("P1-pg3-m5-v1-e4", "P2-pg3-m5-v3-e4"), ("P1-pg3-m5-v1-e4-n2", "P2-pg3-m5-v3-e4-n2")],
)
def test_an_event_moves_to_a_voice_line(event_id: str, expected_id: str) -> None:
    moved_id = event_id_on_voice_line(
        event_id=element_id_from_text(event_id),
        part_id=element_id_from_text("P2"),
        voice_number=3,
    )

    assert moved_id == expected_id


def test_a_measure_id_is_not_moved_to_a_voice_line() -> None:
    with pytest.raises(InvalidDomainValueError, match="not the id of a note or rest"):
        event_id_on_voice_line(
            event_id=element_id_from_text("P1-pg3-m5"),
            part_id=element_id_from_text("P2"),
            voice_number=1,
        )


@pytest.mark.parametrize(
    ("event_id", "expected"),
    [("P1-pg3-m5-v1-e4", True), ("P1-pg3-m5-v2-e4", False), ("P1-pg3-m50-v1-e4", False)],
)
def test_an_event_belongs_to_one_voice_of_one_measure(event_id: str, expected: bool) -> None:  # noqa: FBT001 - pytest passes it
    is_of_voice = is_event_of_voice(
        element_id=element_id_from_text(event_id),
        measure_id=element_id_from_text("P1-pg3-m5"),
        voice_number=1,
    )

    assert is_of_voice is expected

import pytest

from app.domain.score.basics.provenance import (
    AlternativeReading,
    BoundingBox,
    NoteReading,
    Provenance,
    ProvenanceOrigin,
    RestReading,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.unit.domain.sample_elements import MIDDLE_C, QUARTER

PAGE_BOX = BoundingBox(x0=0.1, y0=0.2, x1=0.3, y1=0.4)


def test_bounding_box_accepts_the_whole_page() -> None:
    whole_page = BoundingBox(x0=0.0, y0=0.0, x1=1.0, y1=1.0)

    assert (whole_page.x1, whole_page.y1) == (1.0, 1.0)


def test_bounding_box_rejects_left_edge_off_the_page() -> None:
    with pytest.raises(InvalidDomainValueError, match="x0"):
        BoundingBox(x0=-0.1, y0=0.2, x1=0.3, y1=0.4)


def test_bounding_box_rejects_top_edge_off_the_page() -> None:
    with pytest.raises(InvalidDomainValueError, match="y0"):
        BoundingBox(x0=0.1, y0=-0.2, x1=0.3, y1=0.4)


def test_bounding_box_rejects_right_edge_off_the_page() -> None:
    with pytest.raises(InvalidDomainValueError, match="x1"):
        BoundingBox(x0=0.1, y0=0.2, x1=1.3, y1=0.4)


def test_bounding_box_rejects_bottom_edge_off_the_page() -> None:
    with pytest.raises(InvalidDomainValueError, match="y1"):
        BoundingBox(x0=0.1, y0=0.2, x1=0.3, y1=1.4)


def test_bounding_box_rejects_zero_width() -> None:
    with pytest.raises(InvalidDomainValueError, match="left of x1"):
        BoundingBox(x0=0.3, y0=0.2, x1=0.3, y1=0.4)


def test_bounding_box_rejects_top_below_bottom() -> None:
    with pytest.raises(InvalidDomainValueError, match="above y1"):
        BoundingBox(x0=0.1, y0=0.5, x1=0.3, y1=0.4)


def test_provenance_has_no_alternative_readings_by_default() -> None:
    provenance = Provenance(page_number=1, bounding_box=PAGE_BOX, confidence=1.0)

    assert provenance.alternative_readings == ()


def test_provenance_keeps_note_and_rest_alternatives() -> None:
    note_reading = AlternativeReading(
        reading=NoteReading(pitch=MIDDLE_C, duration=QUARTER), confidence=0.3
    )
    rest_reading = AlternativeReading(reading=RestReading(duration=QUARTER), confidence=0.1)

    provenance = Provenance(
        page_number=2,
        bounding_box=PAGE_BOX,
        confidence=0.5,
        alternative_readings=(note_reading, rest_reading),
    )

    assert provenance.alternative_readings == (note_reading, rest_reading)


def test_provenance_is_read_and_has_no_system_by_default() -> None:
    provenance = Provenance(page_number=1, bounding_box=PAGE_BOX, confidence=1.0)

    assert provenance.system_number is None
    assert provenance.origin == ProvenanceOrigin.READ


def test_provenance_keeps_system_number_and_padded_origin() -> None:
    provenance = Provenance(
        page_number=1,
        bounding_box=PAGE_BOX,
        confidence=1.0,
        system_number=3,
        origin=ProvenanceOrigin.PADDED,
    )

    assert provenance.system_number == 3
    assert provenance.origin == ProvenanceOrigin.PADDED


def test_provenance_rejects_system_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="system_number"):
        Provenance(page_number=1, bounding_box=PAGE_BOX, confidence=0.5, system_number=0)


def test_provenance_rejects_page_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        Provenance(page_number=0, bounding_box=PAGE_BOX, confidence=0.5)


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_provenance_rejects_confidence_outside_zero_to_one(confidence: float) -> None:
    with pytest.raises(InvalidDomainValueError, match="confidence"):
        Provenance(page_number=1, bounding_box=PAGE_BOX, confidence=confidence)


def test_alternative_reading_rejects_confidence_above_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="confidence"):
        AlternativeReading(reading=RestReading(duration=QUARTER), confidence=1.5)

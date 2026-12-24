import pytest

from app.domain.assembly.measure_columns import (
    PADDED_MEASURE_CONFIDENCE,
    MeasureColumn,
    measure_id_in_column,
    padded_page_measure,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
    Provenance,
    ProvenanceOrigin,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)

SECOND_PART_ID = element_id_from_text("P2")
FIFTH_COLUMN = MeasureColumn(page_number=3, system_number=2, column_number=5)


def test_measure_id_names_part_page_and_column() -> None:
    measure_id = measure_id_in_column(part_id=SECOND_PART_ID, measure_column=FIFTH_COLUMN)

    assert measure_id == "P2-pg3-m5"


def test_padded_measure_is_empty_and_marked_as_padded() -> None:
    bounding_box = BoundingBox(x0=0.1, y0=0.2, x1=0.3, y1=0.4)

    padded_measure = padded_page_measure(
        part_id=SECOND_PART_ID, measure_column=FIFTH_COLUMN, bounding_box=bounding_box
    )

    assert padded_measure.element_id == "P2-pg3-m5"
    assert padded_measure.voices == (Voice(voice_number=1, staff_number=1, events=()),)
    assert padded_measure.provenance == Provenance(
        page_number=3,
        bounding_box=bounding_box,
        confidence=PADDED_MEASURE_CONFIDENCE,
        system_number=2,
        origin=ProvenanceOrigin.PADDED,
    )


def test_rejects_a_page_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        MeasureColumn(page_number=0, system_number=1, column_number=1)


def test_rejects_a_system_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="system_number"):
        MeasureColumn(page_number=1, system_number=0, column_number=1)


def test_rejects_a_column_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="column_number"):
        MeasureColumn(page_number=1, system_number=1, column_number=0)

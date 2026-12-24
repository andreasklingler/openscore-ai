import pytest

from app.domain.score.basics.provenance import (
    BoundingBox,
    Provenance,
)
from app.domain.shared.validation import InvalidDomainValueError

PAGE_BOX = BoundingBox(x0=0.1, y0=0.2, x1=0.3, y1=0.4)


def test_bounding_box_rejects_zero_width() -> None:
    with pytest.raises(InvalidDomainValueError, match="left of x1"):
        BoundingBox(x0=0.3, y0=0.2, x1=0.3, y1=0.4)


def test_bounding_box_rejects_top_below_bottom() -> None:
    with pytest.raises(InvalidDomainValueError, match="above y1"):
        BoundingBox(x0=0.1, y0=0.5, x1=0.3, y1=0.4)


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_provenance_rejects_confidence_outside_zero_to_one(confidence: float) -> None:
    with pytest.raises(InvalidDomainValueError, match="confidence"):
        Provenance(page_number=1, bounding_box=PAGE_BOX, confidence=confidence)

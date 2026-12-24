import pytest

from app.domain.review.model.edits import (
    RemoveTie,
    ReplaceEvent,
    SetPrintedClef,
    SetPrintedKeySignature,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    RestReading,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.unit.domain.sample_elements import QUARTER

MALFORMED_ID = ElementId("1-not-an-id")


def test_set_printed_clef_is_on_the_first_staff_by_default() -> None:
    edit = SetPrintedClef(element_id=ElementId("P1-pg1-m1"), clef=Clef.BASS)

    assert edit.staff_number == 1


def test_set_printed_clef_rejects_staff_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="staff_number"):
        SetPrintedClef(element_id=ElementId("P1-pg1-m1"), staff_number=0, clef=None)


def test_replace_event_rejects_malformed_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        ReplaceEvent(element_id=MALFORMED_ID, replacement=RestReading(duration=QUARTER))


def test_remove_tie_rejects_malformed_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        RemoveTie(element_id=MALFORMED_ID)


def test_set_printed_key_signature_rejects_malformed_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        SetPrintedKeySignature(element_id=MALFORMED_ID, key_signature=None)


def test_set_printed_clef_rejects_malformed_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        SetPrintedClef(element_id=MALFORMED_ID, clef=None)

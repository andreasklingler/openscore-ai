import pytest

from app.domain.jobs import PageFailureReason
from app.domain.pages import FailedPage, PageMeasure, TranscribedPage
from app.domain.score.element_id import ElementId
from app.domain.validation import InvalidDomainValueError
from tests.unit.domain.sample_elements import sample_provenance, sample_voice


def test_transcribed_page_keeps_measures_in_reading_order() -> None:
    first_measure = PageMeasure(
        element_id=ElementId("P1-pg2-m1"),
        voices=(sample_voice("P1-pg2-m1-v1-e1"),),
        provenance=sample_provenance(),
    )
    second_measure = PageMeasure(
        element_id=ElementId("P1-pg2-m2"),
        voices=(sample_voice("P1-pg2-m2-v1-e1"),),
        provenance=sample_provenance(),
    )

    page = TranscribedPage(page_number=2, measures=(first_measure, second_measure))

    assert page.measures == (first_measure, second_measure)


def test_transcribed_page_rejects_page_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        TranscribedPage(page_number=0, measures=())


def test_page_measure_rejects_no_voices() -> None:
    with pytest.raises(InvalidDomainValueError, match="voices"):
        PageMeasure(element_id=ElementId("P1-pg1-m1"), voices=(), provenance=sample_provenance())


def test_page_measure_rejects_malformed_element_id() -> None:
    with pytest.raises(InvalidDomainValueError, match="element id"):
        PageMeasure(
            element_id=ElementId("P1_pg1_m1"),
            voices=(sample_voice("P1-pg1-m1-v1-e1"),),
            provenance=sample_provenance(),
        )


def test_failed_page_keeps_its_reason() -> None:
    failed_page = FailedPage(page_number=3, reason=PageFailureReason.INVALID_OUTPUT)

    assert failed_page.reason is PageFailureReason.INVALID_OUTPUT


def test_failed_page_rejects_page_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        FailedPage(page_number=0, reason=PageFailureReason.REFUSED)

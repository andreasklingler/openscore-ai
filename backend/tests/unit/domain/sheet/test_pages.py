import pytest

from app.domain.jobs.job import (
    PageFailureReason,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from app.domain.sheet.pages import (
    FailedPage,
    MultiStaffPage,
    PageMeasure,
    PageMetadata,
    PageStaff,
    PageSystem,
    TranscribedPage,
)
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


def staff_with_measures(*, staff_number: int, measure_count: int) -> PageStaff:
    measures = tuple(
        PageMeasure(
            element_id=ElementId(f"P{staff_number}-pg1-m{column}"),
            voices=(sample_voice(f"P{staff_number}-pg1-m{column}-v1-e1"),),
            provenance=sample_provenance(),
        )
        for column in range(1, measure_count + 1)
    )
    return PageStaff(staff_number=staff_number, measures=measures)


def test_multi_staff_page_keeps_systems_and_metadata() -> None:
    system = PageSystem(
        system_number=1,
        staves=(
            staff_with_measures(staff_number=1, measure_count=2),
            staff_with_measures(staff_number=2, measure_count=2),
        ),
    )
    metadata = PageMetadata(title="Kyrie")

    page = MultiStaffPage(page_number=1, metadata=metadata, systems=(system,))

    assert page.systems == (system,)
    assert page.metadata.title == "Kyrie"


def test_multi_staff_page_has_no_metadata_by_default() -> None:
    page = MultiStaffPage(page_number=1, systems=())

    assert page.metadata == PageMetadata(title=None, composer=None, date_text=None)


def test_page_system_rejects_staves_with_different_measure_counts() -> None:
    staves = (
        staff_with_measures(staff_number=1, measure_count=2),
        staff_with_measures(staff_number=2, measure_count=1),
    )

    with pytest.raises(InvalidDomainValueError, match="same measure count"):
        PageSystem(system_number=1, staves=staves)


def test_page_system_rejects_staves_out_of_order() -> None:
    staves = (
        staff_with_measures(staff_number=2, measure_count=1),
        staff_with_measures(staff_number=1, measure_count=1),
    )

    with pytest.raises(InvalidDomainValueError, match="staff numbers"):
        PageSystem(system_number=1, staves=staves)


def test_page_system_rejects_no_staves() -> None:
    with pytest.raises(InvalidDomainValueError, match="staves"):
        PageSystem(system_number=1, staves=())


def test_page_system_rejects_system_number_below_one() -> None:
    staves = (staff_with_measures(staff_number=1, measure_count=1),)

    with pytest.raises(InvalidDomainValueError, match="system_number"):
        PageSystem(system_number=0, staves=staves)


def test_page_staff_rejects_staff_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="staff_number"):
        PageStaff(staff_number=0, measures=())


def test_multi_staff_page_rejects_a_skipped_system() -> None:
    staves = (staff_with_measures(staff_number=1, measure_count=1),)
    systems = (
        PageSystem(system_number=1, staves=staves),
        PageSystem(system_number=3, staves=staves),
    )

    with pytest.raises(InvalidDomainValueError, match="system numbers"):
        MultiStaffPage(page_number=1, systems=systems)


def test_multi_staff_page_rejects_page_number_below_one() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        MultiStaffPage(page_number=0, systems=())

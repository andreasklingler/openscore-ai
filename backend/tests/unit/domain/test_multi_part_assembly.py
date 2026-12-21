from collections.abc import Sequence
from dataclasses import replace

import pytest

from app.domain.assembly import NoMeasuresToAssembleError, PartIdentity
from app.domain.jobs import PageFailureReason
from app.domain.multi_part_assembly import (
    ScoreMetadata,
    assemble_score_from_multi_staff_pages,
    assemble_score_with_parts_by_position,
    score_metadata_from_page_output,
)
from app.domain.pages import (
    FailedPage,
    MultiStaffPage,
    PageMeasure,
    PageMetadata,
    PageStaff,
    PageSystem,
)
from app.domain.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
    staff_assignments_from_pages,
)
from app.domain.score.element_id import ElementId, element_id_from_text
from app.domain.score.events import Event, Note
from app.domain.score.measure import Voice
from app.domain.score.provenance import BoundingBox, ProvenanceOrigin
from app.domain.score.score import Part, Score
from app.domain.validation import InvalidDomainValueError
from tests.unit.domain.sample_elements import sample_note, sample_provenance

FAILED_SECOND_PAGE = FailedPage(page_number=2, reason=PageFailureReason.INVALID_OUTPUT)


def _measure(element_id: str) -> PageMeasure:
    """A measure whose only note is tied to the next one."""
    tied_note = replace(sample_note(f"{element_id}-v1-e1"), tied_to_next=True)
    return PageMeasure(
        element_id=element_id_from_text(element_id),
        voices=(Voice(voice_number=1, events=(tied_note,)),),
        provenance=sample_provenance(),
    )


def _system(*, system_number: int, measure_ids_of_staves: Sequence[Sequence[str]]) -> PageSystem:
    staves = tuple(
        PageStaff(
            staff_number=staff_number,
            measures=tuple(_measure(measure_id) for measure_id in measure_ids),
        )
        for staff_number, measure_ids in enumerate(measure_ids_of_staves, start=1)
    )
    return PageSystem(system_number=system_number, staves=staves)


def _two_part_page(*, page_number: int) -> MultiStaffPage:
    """A page with one system: two staves with one measure each."""
    system = _system(
        system_number=1,
        measure_ids_of_staves=[[f"P1-pg{page_number}-m1"], [f"P2-pg{page_number}-m1"]],
    )
    return MultiStaffPage(page_number=page_number, systems=(system,))


def _page_with_metadata(*, page_number: int, metadata: PageMetadata) -> MultiStaffPage:
    return MultiStaffPage(page_number=page_number, metadata=metadata, systems=())


def _assembled_score(pages: Sequence[MultiStaffPage | FailedPage]) -> Score:
    read_pages = [page for page in pages if isinstance(page, MultiStaffPage)]
    part_assignment = staff_assignments_from_pages(read_pages)
    return assemble_score_from_multi_staff_pages(pages=pages, part_assignment=part_assignment)


def _ids_and_indexes(part: Part) -> list[tuple[str, int]]:
    return [(measure.element_id, measure.index) for measure in part.measures]


def _is_tied(event: Event) -> bool:
    return isinstance(event, Note) and event.tied_to_next


def _tie_flags(part: Part) -> list[bool]:
    """Whether the first event of each measure of the part is tied."""
    return [_is_tied(measure.voices[0].events[0]) for measure in part.measures]


def test_builds_one_part_per_assigned_part() -> None:
    page = _two_part_page(page_number=1)
    part_assignment = replace(
        staff_assignments_from_pages([page]),
        parts=(
            PartIdentity(element_id=ElementId("P1"), name="Soprano"),
            PartIdentity(element_id=ElementId("P2"), name="Alto"),
        ),
    )

    score = assemble_score_from_multi_staff_pages(pages=[page], part_assignment=part_assignment)

    assert [(part.element_id, part.name) for part in score.parts] == [
        ("P1", "Soprano"),
        ("P2", "Alto"),
    ]


def test_parts_share_measure_indexes_across_systems_and_pages() -> None:
    first_page = MultiStaffPage(
        page_number=1,
        systems=(
            _system(
                system_number=1,
                measure_ids_of_staves=[["P1-pg1-m1", "P1-pg1-m2"], ["P2-pg1-m1", "P2-pg1-m2"]],
            ),
            _system(system_number=2, measure_ids_of_staves=[["P1-pg1-m3"], ["P2-pg1-m3"]]),
        ),
    )

    score = _assembled_score([_two_part_page(page_number=2), first_page])

    assert _ids_and_indexes(score.parts[0]) == [
        ("P1-pg1-m1", 0),
        ("P1-pg1-m2", 1),
        ("P1-pg1-m3", 2),
        ("P1-pg2-m1", 3),
    ]
    assert _ids_and_indexes(score.parts[1]) == [
        ("P2-pg1-m1", 0),
        ("P2-pg1-m2", 1),
        ("P2-pg1-m3", 2),
        ("P2-pg2-m1", 3),
    ]


def test_takes_the_part_of_a_staff_from_the_assignment_not_from_its_place() -> None:
    page = _two_part_page(page_number=1)
    upper_staff = StaffPosition(page_number=1, system_number=1, staff_number=1)
    lower_staff = StaffPosition(page_number=1, system_number=1, staff_number=2)
    part_assignment = PartAssignment(
        parts=(
            PartIdentity(element_id=ElementId("Flute"), name="Flute"),
            PartIdentity(element_id=ElementId("Oboe"), name="Oboe"),
        ),
        staff_assignments=(
            _assignment(position=upper_staff, part_id="Oboe"),
            _assignment(position=lower_staff, part_id="Flute"),
        ),
    )

    score = assemble_score_from_multi_staff_pages(pages=[page], part_assignment=part_assignment)

    assert _ids_and_indexes(score.parts[0]) == [("P2-pg1-m1", 0)]
    assert _ids_and_indexes(score.parts[1]) == [("P1-pg1-m1", 0)]


def _assignment(*, position: StaffPosition, part_id: str) -> StaffAssignment:
    return StaffAssignment(position=position, voices=(AssignedVoice(part_id=ElementId(part_id)),))


def test_fills_a_part_without_a_staff_in_a_system_with_padded_measures() -> None:
    page = MultiStaffPage(
        page_number=1,
        systems=(
            _system(system_number=1, measure_ids_of_staves=[["P1-pg1-m1"], ["P2-pg1-m1"]]),
            _system(system_number=2, measure_ids_of_staves=[["P1-pg1-m2", "P1-pg1-m3"]]),
            _system(system_number=3, measure_ids_of_staves=[["P1-pg1-m4"], ["P2-pg1-m4"]]),
        ),
    )

    score = _assembled_score([page])

    second_part = score.parts[1]
    assert _ids_and_indexes(second_part) == [
        ("P2-pg1-m1", 0),
        ("P2-pg1-m2", 1),
        ("P2-pg1-m3", 2),
        ("P2-pg1-m4", 3),
    ]
    assert [measure.provenance.origin for measure in second_part.measures] == [
        ProvenanceOrigin.READ,
        ProvenanceOrigin.PADDED,
        ProvenanceOrigin.PADDED,
        ProvenanceOrigin.READ,
    ]
    assert second_part.measures[1].provenance.system_number == 2
    assert second_part.measures[1].voices == (Voice(voice_number=1, events=()),)


def test_box_of_a_filled_measure_spans_the_column_on_the_staves_that_are_there() -> None:
    upper_measure = _measure_with_box(
        element_id="P1-pg1-m1", bounding_box=BoundingBox(x0=0.1, y0=0.1, x1=0.4, y1=0.2)
    )
    lower_measure = _measure_with_box(
        element_id="P2-pg1-m1", bounding_box=BoundingBox(x0=0.2, y0=0.3, x1=0.5, y1=0.4)
    )
    short_system = PageSystem(
        system_number=1,
        staves=(
            PageStaff(staff_number=1, measures=(upper_measure,)),
            PageStaff(staff_number=2, measures=(lower_measure,)),
        ),
    )
    full_system = _system(
        system_number=2, measure_ids_of_staves=[["P1-pg1-m2"], ["P2-pg1-m2"], ["P3-pg1-m2"]]
    )
    page = MultiStaffPage(page_number=1, systems=(short_system, full_system))

    score = _assembled_score([page])

    filled_measure = score.parts[2].measures[0]
    assert filled_measure.provenance.bounding_box == BoundingBox(x0=0.1, y0=0.1, x1=0.5, y1=0.4)


def _measure_with_box(*, element_id: str, bounding_box: BoundingBox) -> PageMeasure:
    provenance = replace(sample_provenance(), bounding_box=bounding_box)
    return replace(_measure(element_id), provenance=provenance)


def test_skips_a_failed_page_in_every_part() -> None:
    pages = [_two_part_page(page_number=1), FAILED_SECOND_PAGE, _two_part_page(page_number=3)]

    score = _assembled_score(pages)

    assert _ids_and_indexes(score.parts[0]) == [("P1-pg1-m1", 0), ("P1-pg3-m1", 1)]
    assert _ids_and_indexes(score.parts[1]) == [("P2-pg1-m1", 0), ("P2-pg3-m1", 1)]


def test_drops_ties_into_a_failed_page_in_every_part() -> None:
    pages = [_two_part_page(page_number=1), FAILED_SECOND_PAGE, _two_part_page(page_number=3)]

    score = _assembled_score(pages)

    assert _tie_flags(score.parts[0]) == [False, True]
    assert _tie_flags(score.parts[1]) == [False, True]


def test_drops_a_tie_into_a_failed_page_before_padded_measures() -> None:
    first_page = MultiStaffPage(
        page_number=1,
        systems=(
            _system(system_number=1, measure_ids_of_staves=[["P1-pg1-m1"], ["P2-pg1-m1"]]),
            _system(system_number=2, measure_ids_of_staves=[["P1-pg1-m2"]]),
        ),
    )

    score = _assembled_score([first_page, FAILED_SECOND_PAGE])

    second_part = score.parts[1]
    assert not _is_tied(second_part.measures[0].voices[0].events[0])
    assert second_part.measures[1].voices[0].events == ()


def test_keeps_ties_over_a_page_break_in_every_part() -> None:
    score = _assembled_score([_two_part_page(page_number=1), _two_part_page(page_number=2)])

    assert _tie_flags(score.parts[0]) == [True, True]
    assert _tie_flags(score.parts[1]) == [True, True]


def test_score_carries_the_printed_metadata() -> None:
    metadata = PageMetadata(title="Kyrie", composer="A. Composer", date_text="Ostern 1891")
    page = replace(_two_part_page(page_number=1), metadata=metadata)

    score = _assembled_score([page])

    assert score.title == "Kyrie"
    assert score.composer == "A. Composer"
    assert score.date_text == "Ostern 1891"


def test_each_metadata_field_comes_from_the_lowest_page_that_prints_it() -> None:
    first_page = _page_with_metadata(page_number=1, metadata=PageMetadata(title="Kyrie"))
    second_page = _page_with_metadata(
        page_number=2, metadata=PageMetadata(title="Gloria", composer="A. Composer")
    )

    metadata = score_metadata_from_page_output([second_page, first_page])

    assert metadata == ScoreMetadata(title="Kyrie", composer="A. Composer", date_text=None)


def test_empty_metadata_text_counts_as_not_printed() -> None:
    first_page = _page_with_metadata(page_number=1, metadata=PageMetadata(title=""))
    second_page = _page_with_metadata(page_number=2, metadata=PageMetadata(title="Kyrie"))

    metadata = score_metadata_from_page_output([first_page, second_page])

    assert metadata.title == "Kyrie"


def test_rejects_a_staff_without_a_part() -> None:
    first_page = _two_part_page(page_number=1)
    assignment_of_first_page = staff_assignments_from_pages([first_page])

    with pytest.raises(InvalidDomainValueError, match="no part is assigned"):
        assemble_score_from_multi_staff_pages(
            pages=[first_page, _two_part_page(page_number=2)],
            part_assignment=assignment_of_first_page,
        )


def test_rejects_two_staves_of_one_system_in_the_same_part() -> None:
    page = _two_part_page(page_number=1)
    part_assignment = PartAssignment(
        parts=(PartIdentity(element_id=ElementId("P1"), name="Piano"),),
        staff_assignments=(
            _assignment(
                position=StaffPosition(page_number=1, system_number=1, staff_number=1),
                part_id="P1",
            ),
            _assignment(
                position=StaffPosition(page_number=1, system_number=1, staff_number=2),
                part_id="P1",
            ),
        ),
    )

    with pytest.raises(InvalidDomainValueError, match="part P1 has 2 staves"):
        assemble_score_from_multi_staff_pages(pages=[page], part_assignment=part_assignment)


def test_rejects_two_pages_with_the_same_page_number() -> None:
    page = _two_part_page(page_number=2)
    part_assignment = staff_assignments_from_pages([page])

    with pytest.raises(InvalidDomainValueError, match="page numbers"):
        assemble_score_from_multi_staff_pages(
            pages=[page, FAILED_SECOND_PAGE], part_assignment=part_assignment
        )


def test_raises_when_no_page_was_read() -> None:
    with pytest.raises(NoMeasuresToAssembleError):
        _assembled_score([FAILED_SECOND_PAGE])


def test_raises_when_the_staves_hold_no_measure() -> None:
    system = _system(system_number=1, measure_ids_of_staves=[[], []])
    page = MultiStaffPage(page_number=1, systems=(system,))

    with pytest.raises(NoMeasuresToAssembleError):
        _assembled_score([page])


def test_a_page_with_a_larger_system_adds_a_part_that_other_pages_fill_with_padding() -> None:
    larger_page = MultiStaffPage(
        page_number=2,
        systems=(
            _system(
                system_number=1,
                measure_ids_of_staves=[["P1-pg2-m1"], ["P2-pg2-m1"], ["P3-pg2-m1"]],
            ),
        ),
    )

    score = assemble_score_with_parts_by_position([_two_part_page(page_number=1), larger_page])

    third_part = score.parts[2]
    assert _ids_and_indexes(third_part) == [("P3-pg1-m1", 0), ("P3-pg2-m1", 1)]
    assert [measure.provenance.origin for measure in third_part.measures] == [
        ProvenanceOrigin.PADDED,
        ProvenanceOrigin.READ,
    ]


def test_staves_keep_their_parts_when_a_failed_page_is_read_later() -> None:
    first_page = _two_part_page(page_number=1)
    first_score = assemble_score_with_parts_by_position([first_page, FAILED_SECOND_PAGE])

    later_score = assemble_score_with_parts_by_position([first_page, _two_part_page(page_number=2)])

    for first_part, later_part in zip(first_score.parts, later_score.parts, strict=True):
        assert later_part.element_id == first_part.element_id
        assert later_part.measures[0].element_id == first_part.measures[0].element_id

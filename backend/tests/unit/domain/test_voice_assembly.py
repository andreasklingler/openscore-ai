from dataclasses import replace

import pytest

from app.domain.assembly import NoMeasuresToAssembleError, PartIdentity
from app.domain.jobs import PageFailureReason
from app.domain.pages import FailedPage, MultiStaffPage, PageMeasure, PageStaff, PageSystem
from app.domain.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.score.element_id import ElementId
from app.domain.score.events import Chord, Note, Rest, notes_and_rests_of_event
from app.domain.score.measure import Voice
from app.domain.score.provenance import ProvenanceOrigin
from app.domain.score.score import Part, Score
from app.domain.score.signatures import Clef, StaffClef
from app.domain.validation import InvalidDomainValueError
from app.domain.voice_assembly import assemble_score_from_voiced_pages
from tests.unit.domain.sample_elements import sample_note, sample_provenance


def _measure(*, measure_id: str, voice_numbers: tuple[int, ...]) -> PageMeasure:
    """A measure with one note per voice, the ids as conversion gives them for part P1 or P2."""
    voices = tuple(
        Voice(
            voice_number=number,
            events=(sample_note(f"P{number}-{measure_id}-v1-e1"),),
        )
        for number in voice_numbers
    )
    return PageMeasure(
        element_id=ElementId(f"P1-{measure_id}"), voices=voices, provenance=sample_provenance()
    )


def _page(*systems: tuple[PageMeasure, ...]) -> MultiStaffPage:
    """Page 1 with, per system, one staff per tuple of measures."""
    return MultiStaffPage(
        page_number=1,
        systems=tuple(
            PageSystem(
                system_number=system_number,
                staves=tuple(
                    PageStaff(staff_number=staff_number, measures=(measure,))
                    for staff_number, measure in enumerate(measures, start=1)
                ),
            )
            for system_number, measures in enumerate(systems, start=1)
        ),
    )


def _staff(*, system: int, staff: int, voices: tuple[AssignedVoice, ...]) -> StaffAssignment:
    position = StaffPosition(page_number=1, system_number=system, staff_number=staff)
    return StaffAssignment(position=position, voices=voices)


def _split_voices() -> tuple[AssignedVoice, ...]:
    return (
        AssignedVoice(part_id=ElementId("P1"), read_voice_number=1),
        AssignedVoice(part_id=ElementId("P2"), read_voice_number=2),
    )


def _identities(*part_ids: str) -> tuple[PartIdentity, ...]:
    return tuple(PartIdentity(element_id=ElementId(part_id), name=part_id) for part_id in part_ids)


def _split_assignment(*, system_count: int = 1) -> PartAssignment:
    return PartAssignment(
        parts=_identities("P1", "P2"),
        staff_assignments=tuple(
            _staff(system=system, staff=1, voices=_split_voices())
            for system in range(1, system_count + 1)
        ),
    )


def _event_ids(part: Part) -> list[str]:
    return [
        element.element_id
        for measure in part.measures
        for voice in measure.voices
        for event in voice.events
        for element in notes_and_rests_of_event(event)
    ]


def _assemble(*, page: MultiStaffPage, assignment: PartAssignment) -> Score:
    return assemble_score_from_voiced_pages(pages=[page], part_assignment=assignment)


def test_the_two_voices_of_a_split_staff_become_two_linked_parts() -> None:
    page = _page((_measure(measure_id="pg1-m1", voice_numbers=(1, 2)),))

    soprano, alto = _assemble(page=page, assignment=_split_assignment()).parts

    assert _event_ids(soprano) == ["P1-pg1-m1-v1-e1"]
    assert _event_ids(alto) == ["P2-pg1-m1-v1-e1"]
    assert alto.measures[0].element_id == "P2-pg1-m1"
    assert (soprano.shares_staff_with, alto.shares_staff_with) == ("P2", "P1")


def test_a_single_voice_on_a_split_staff_is_copied_with_its_own_ids() -> None:
    page = _page((_measure(measure_id="pg1-m1", voice_numbers=(1,)),))

    soprano, alto = _assemble(page=page, assignment=_split_assignment()).parts

    assert _event_ids(soprano) == ["P1-pg1-m1-v1-e1"]
    assert _event_ids(alto) == ["P2-pg1-m1-v1-e1"]


def test_a_copied_chord_gets_its_own_note_ids() -> None:
    notes = tuple(sample_note(f"P1-pg1-m1-v1-e1-n{number}") for number in (1, 2))
    measure = _measure(measure_id="pg1-m1", voice_numbers=(1,))
    measure = replace(measure, voices=(Voice(voice_number=1, events=(Chord(notes=notes),)),))

    _, alto = _assemble(page=_page((measure,)), assignment=_split_assignment()).parts

    assert _event_ids(alto) == ["P2-pg1-m1-v1-e1-n1", "P2-pg1-m1-v1-e1-n2"]


def test_an_empty_measure_stays_empty_in_both_parts() -> None:
    measure = _measure(measure_id="pg1-m1", voice_numbers=(1,))
    measure = replace(measure, voices=(Voice(voice_number=1, events=()),))

    score = _assemble(page=_page((measure,)), assignment=_split_assignment())

    assert [_event_ids(part) for part in score.parts] == [[], []]


def test_a_part_that_a_system_leaves_out_rests_there() -> None:
    first = _measure(measure_id="pg1-m1", voice_numbers=(1,))
    second = _measure(measure_id="pg1-m2", voice_numbers=(1,))
    assignment = PartAssignment(
        parts=_identities("P1", "P2"),
        staff_assignments=(
            _staff(system=1, staff=1, voices=(AssignedVoice(part_id=ElementId("P1")),)),
            _staff(system=1, staff=2, voices=(AssignedVoice(part_id=ElementId("P2")),)),
            _staff(system=2, staff=1, voices=(AssignedVoice(part_id=ElementId("P1")),)),
        ),
    )

    score = _assemble(
        page=_page((first, first_in_part_two(first)), (second,)), assignment=assignment
    )

    rest_measure = score.parts[1].measures[1]
    (rest,) = rest_measure.voices[0].events
    assert isinstance(rest, Rest)
    assert rest.is_full_measure
    assert rest.element_id == "P2-pg1-m2-v1-e1"
    assert rest_measure.provenance.origin is ProvenanceOrigin.IMPLIED_BY_LAYOUT
    assert score.parts[1].shares_staff_with is None


def first_in_part_two(measure: PageMeasure) -> PageMeasure:
    voice = Voice(voice_number=1, events=(sample_note("P2-pg1-m1-v1-e1"),))
    return replace(measure, element_id=ElementId("P2-pg1-m1"), voices=(voice,))


def test_the_staves_of_a_keyboard_part_become_voices_and_clefs_of_one_part() -> None:
    upper = replace(
        _measure(measure_id="pg1-m1", voice_numbers=(1,)),
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.TREBLE),),
    )
    lower_note: Note = sample_note("P1-pg1-m1-v3-e1")
    lower = replace(
        upper,
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.BASS),),
        voices=(Voice(voice_number=1, events=(lower_note,)),),
    )
    assignment = PartAssignment(
        parts=_identities("P1"),
        staff_assignments=tuple(
            _staff(
                system=1,
                staff=staff,
                voices=(
                    AssignedVoice(
                        part_id=ElementId("P1"),
                        staff_number_in_part=staff,
                        voice_number_in_part=2 * staff - 1,
                    ),
                ),
            )
            for staff in (1, 2)
        ),
    )

    (piano,) = _assemble(page=_page((upper, lower)), assignment=assignment).parts

    (measure,) = piano.measures
    assert [(v.voice_number, v.staff_number) for v in measure.voices] == [(1, 1), (3, 2)]
    assert [(c.staff_number, c.clef) for c in measure.printed_clefs] == [
        (1, Clef.TREBLE),
        (2, Clef.BASS),
    ]


def test_a_skipped_staff_is_left_out_of_the_score() -> None:
    measure = _measure(measure_id="pg1-m1", voice_numbers=(1,))
    assignment = replace(
        _split_assignment(),
        skipped_positions=frozenset(
            {StaffPosition(page_number=1, system_number=1, staff_number=2)}
        ),
    )

    score = _assemble(page=_page((measure, measure)), assignment=assignment)

    assert [part.element_id for part in score.parts] == ["P1", "P2"]


def test_a_failed_page_adds_no_measures() -> None:
    page = _page((_measure(measure_id="pg1-m1", voice_numbers=(1, 2)),))
    failed_page = FailedPage(page_number=2, reason=PageFailureReason.REQUEST_REJECTED)

    score = assemble_score_from_voiced_pages(
        pages=[page, failed_page], part_assignment=_split_assignment()
    )

    assert len(score.parts[0].measures) == 1


def test_a_staff_without_a_part_is_rejected() -> None:
    measure = _measure(measure_id="pg1-m1", voice_numbers=(1,))

    with pytest.raises(InvalidDomainValueError):
        _assemble(page=_page((measure, measure)), assignment=_split_assignment())


def test_a_sheet_without_parts_has_nothing_to_assemble() -> None:
    assignment = PartAssignment(parts=(), staff_assignments=())

    with pytest.raises(NoMeasuresToAssembleError):
        assemble_score_from_voiced_pages(pages=[], part_assignment=assignment)


def test_a_score_rejects_a_shared_staff_with_an_unknown_part() -> None:
    page = _page((_measure(measure_id="pg1-m1", voice_numbers=(1, 2)),))
    (soprano, alto) = _assemble(page=page, assignment=_split_assignment()).parts

    with pytest.raises(InvalidDomainValueError):
        Score(parts=(replace(soprano, shares_staff_with=ElementId("P9")), alto))

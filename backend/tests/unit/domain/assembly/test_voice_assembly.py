from dataclasses import replace

import pytest

from app.domain.assembly.part_assembly import (
    NoMeasuresToAssembleError,
)
from app.domain.assembly.voice_assembly import (
    assemble_score_from_voiced_pages,
)
from app.domain.jobs.job import (
    PageFailureReason,
)
from app.domain.parts.part_assignment import (
    AssignedVoice,
    PartAssignment,
    StaffAssignment,
    StaffPosition,
)
from app.domain.parts.part_identity import (
    PartIdentity,
)
from app.domain.score.basics.element_id import (
    ElementId,
)
from app.domain.score.basics.provenance import (
    BoundingBox,
    ProvenanceOrigin,
)
from app.domain.score.basics.signatures import (
    Clef,
    KeySignature,
    StaffClef,
    TimeSignature,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
)
from app.domain.score.marks.closing_bar_line import (
    ClosingBarLine,
)
from app.domain.score.marks.jumps import (
    JumpInstruction,
    JumpMarks,
)
from app.domain.score.marks.repeats import (
    RepeatMarks,
)
from app.domain.score.model.events import (
    Chord,
    Note,
    Rest,
    notes_and_rests_of_event,
)
from app.domain.score.model.measure import (
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.domain.score.views.playback_order import (
    jump_marks_of_parts,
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
)
from tests.unit.domain.sample_elements import sample_note, sample_provenance


def _measure(*, measure_id: str, voice_numbers: tuple[int, ...]) -> PageMeasure:
    """A measure of staff 1 with one note per voice, the ids as conversion gives them."""
    voices = tuple(
        Voice(
            voice_number=number,
            events=(sample_note(f"P1-{measure_id}-v{number}-e1"),),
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


def _measure_in_part_two(measure: PageMeasure) -> PageMeasure:
    voice = Voice(voice_number=1, events=(sample_note("P2-pg1-m1-v1-e1"),))
    return replace(measure, element_id=ElementId("P2-pg1-m1"), voices=(voice,))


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
        page=_page((first, _measure_in_part_two(first)), (second,)), assignment=assignment
    )

    rest_measure = score.parts[1].measures[1]
    (rest,) = rest_measure.voices[0].events
    assert isinstance(rest, Rest)
    assert rest.is_full_measure
    assert rest.element_id == "P2-pg1-m2-v1-e1"
    assert rest_measure.provenance.origin is ProvenanceOrigin.IMPLIED_BY_LAYOUT
    assert score.parts[1].shares_staff_with is None


def test_the_staves_of_a_keyboard_part_become_voices_and_clefs_of_one_part() -> None:
    upper = replace(
        _measure(measure_id="pg1-m1", voice_numbers=(1,)),
        printed_clefs=(StaffClef(staff_number=1, clef=Clef.TREBLE),),
    )
    lower_note: Note = sample_note("P2-pg1-m1-v1-e1")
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
    assert measure.voices[1].events[0] == replace(
        lower_note, element_id=ElementId("P1-pg1-m1-v3-e1")
    )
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


def test_a_left_out_part_takes_over_the_signatures_of_the_column() -> None:
    first = _measure(measure_id="pg1-m1", voice_numbers=(1,))
    second = replace(
        _measure(measure_id="pg1-m2", voice_numbers=(1,)),
        printed_time_signature=TimeSignature(beats=3, beat_unit=4),
        printed_key_signature=KeySignature(fifths=1),
    )
    assignment = PartAssignment(
        parts=_identities("P1", "P2"),
        staff_assignments=(
            _staff(system=1, staff=1, voices=(AssignedVoice(part_id=ElementId("P1")),)),
            _staff(system=1, staff=2, voices=(AssignedVoice(part_id=ElementId("P2")),)),
            _staff(system=2, staff=1, voices=(AssignedVoice(part_id=ElementId("P1")),)),
        ),
    )
    page = _page((first, _measure_in_part_two(first)), (second,))

    rest_measure = _assemble(page=page, assignment=assignment).parts[1].measures[1]

    assert rest_measure.printed_time_signature == TimeSignature(beats=3, beat_unit=4)
    assert rest_measure.printed_key_signature == KeySignature(fifths=1)
    assert rest_measure.provenance.confidence == 1.0


def test_unison_written_only_in_the_lower_voice_goes_to_both_parts() -> None:
    measure = _measure(measure_id="pg1-m1", voice_numbers=(1, 2))
    empty_upper_voice = Voice(voice_number=1, events=())
    measure = replace(measure, voices=(empty_upper_voice, measure.voices[1]))

    soprano, alto = _assemble(page=_page((measure,)), assignment=_split_assignment()).parts

    assert _event_ids(soprano) == ["P1-pg1-m1-v1-e1"]
    assert _event_ids(alto) == ["P2-pg1-m1-v1-e1"]


def test_a_tie_stays_on_its_voice_line_except_into_a_failed_page() -> None:
    tied_note = replace(sample_note("P2-pg1-m1-v1-e1"), tied_to_next=True)
    measure = _measure(measure_id="pg1-m1", voice_numbers=(1, 2))
    measure = replace(
        measure, voices=(measure.voices[0], Voice(voice_number=2, events=(tied_note,)))
    )
    page = _page((measure,))
    failed_page = FailedPage(page_number=2, reason=PageFailureReason.REQUEST_REJECTED)

    complete = _assemble(page=page, assignment=_split_assignment())
    with_gap = assemble_score_from_voiced_pages(
        pages=[page, failed_page], part_assignment=_split_assignment()
    )

    assert [_is_tied(part) for part in complete.parts] == [False, True]
    assert [_is_tied(part) for part in with_gap.parts] == [False, False]


def _is_tied(part: Part) -> bool:
    event = part.measures[0].voices[0].events[0]
    assert isinstance(event, Note)
    return event.tied_to_next


def test_a_joint_part_keeps_both_voices_and_its_singers() -> None:
    line_type = VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO)
    identity = PartIdentity(element_id=ElementId("P1"), name="S/A", voice_line_types=(line_type,))
    voices = tuple(
        AssignedVoice(
            part_id=ElementId("P1"), read_voice_number=number, voice_number_in_part=number
        )
        for number in (1, 2)
    )
    assignment = PartAssignment(
        parts=(identity,), staff_assignments=(_staff(system=1, staff=1, voices=voices),)
    )
    page = _page((_measure(measure_id="pg1-m1", voice_numbers=(1,)),))

    (part,) = _assemble(page=page, assignment=assignment).parts

    assert [voice.voice_number for voice in part.measures[0].voices] == [1]
    assert part.voice_line_types == (line_type,)
    assert part.shares_staff_with is None


def test_parts_of_a_shared_staff_must_name_each_other() -> None:
    page = _page((_measure(measure_id="pg1-m1", voice_numbers=(1, 2)),))
    (soprano, alto) = _assemble(page=page, assignment=_split_assignment()).parts

    with pytest.raises(InvalidDomainValueError):
        Score(parts=(soprano, replace(alto, shares_staff_with=None)))


def test_left_out_part_takes_the_top_staffs_signature_when_staves_disagree() -> None:
    first = _measure(measure_id="pg1-m1", voice_numbers=(1,))
    second = _measure(measure_id="pg1-m2", voice_numbers=(1,))
    top = replace(second, printed_time_signature=TimeSignature(beats=3, beat_unit=4))
    lower = replace(second, printed_time_signature=TimeSignature(beats=4, beat_unit=4))
    assignment = PartAssignment(
        parts=_identities("P1", "P2", "P3"),
        staff_assignments=(
            *(
                _staff(system=1, staff=n, voices=(AssignedVoice(part_id=ElementId(f"P{n}")),))
                for n in (1, 2, 3)
            ),
            *(
                _staff(system=2, staff=n, voices=(AssignedVoice(part_id=ElementId(f"P{n}")),))
                for n in (1, 2)
            ),
        ),
    )
    third_part_measure = replace(
        _measure_in_part_two(first),
        element_id=ElementId("P3-pg1-m1"),
        voices=(Voice(voice_number=1, events=(sample_note("P3-pg1-m1-v1-e1"),)),),
    )
    second_staff = replace(
        lower,
        element_id=ElementId("P2-pg1-m2"),
        voices=(Voice(voice_number=1, events=(sample_note("P2-pg1-m2-v1-e1"),)),),
    )
    page = _page((first, _measure_in_part_two(first), third_part_measure), (top, second_staff))

    rest_measure = _assemble(page=page, assignment=assignment).parts[2].measures[1]

    assert rest_measure.printed_time_signature == TimeSignature(beats=3, beat_unit=4)


def test_score_carries_the_printed_metadata() -> None:
    metadata = PageMetadata(title="Kyrie", composer="A. Composer", date_text="Ostern 1891")
    page = replace(_page((_measure(measure_id="pg1-m1", voice_numbers=(1,)),)), metadata=metadata)

    score = _assemble(page=page, assignment=_split_assignment())

    assert (score.title, score.composer, score.date_text) == (
        "Kyrie",
        "A. Composer",
        "Ostern 1891",
    )


def test_parts_share_measure_indexes_across_systems_and_pages() -> None:
    first_page = _page(
        (_measure(measure_id="pg1-m1", voice_numbers=(1,)),),
        (_measure(measure_id="pg1-m2", voice_numbers=(1,)),),
    )
    second_page = replace(
        _page((_measure(measure_id="pg2-m1", voice_numbers=(1,)),)), page_number=2
    )
    assignment = _split_assignment(system_count=2)
    second_page_staff = StaffAssignment(
        position=StaffPosition(page_number=2, system_number=1, staff_number=1),
        voices=_split_voices(),
    )
    assignment = replace(
        assignment, staff_assignments=(*assignment.staff_assignments, second_page_staff)
    )

    score = assemble_score_from_voiced_pages(
        pages=[second_page, first_page], part_assignment=assignment
    )

    for part in score.parts:
        assert [measure.index for measure in part.measures] == [0, 1, 2]


def _boxed(*, measure: PageMeasure, box: BoundingBox) -> PageMeasure:
    return replace(measure, provenance=replace(sample_provenance(), bounding_box=box))


def test_box_of_a_left_out_measure_spans_the_column() -> None:
    full_system = tuple(_measure(measure_id="pg1-m1", voice_numbers=(1,)) for _ in (1, 2, 3))
    upper = _boxed(
        measure=_measure(measure_id="pg1-m2", voice_numbers=(1,)),
        box=BoundingBox(x0=0.1, y0=0.1, x1=0.4, y1=0.2),
    )
    lower = _boxed(
        measure=_measure(measure_id="pg1-m2", voice_numbers=(1,)),
        box=BoundingBox(x0=0.2, y0=0.3, x1=0.5, y1=0.4),
    )
    staves_by_system = ((1, (1, 2, 3)), (2, (1, 2)))
    assignment = PartAssignment(
        parts=_identities("P1", "P2", "P3"),
        staff_assignments=tuple(
            _staff(
                system=system, staff=staff, voices=(AssignedVoice(part_id=ElementId(f"P{staff}")),)
            )
            for system, staves in staves_by_system
            for staff in staves
        ),
    )

    score = _assemble(page=_page(full_system, (upper, lower)), assignment=assignment)

    assert score.parts[2].measures[1].provenance.bounding_box == BoundingBox(
        x0=0.1, y0=0.1, x1=0.5, y1=0.4
    )


def test_a_voice_with_events_but_no_part_is_rejected() -> None:
    page = _page((_measure(measure_id="pg1-m1", voice_numbers=(1, 2)),))
    first_voice_only = PartAssignment(
        parts=_identities("P1"),
        staff_assignments=(_staff(system=1, staff=1, voices=_split_voices()[:1]),),
    )

    with pytest.raises(InvalidDomainValueError, match="voice 2"):
        _assemble(page=page, assignment=first_voice_only)


def test_a_left_out_part_takes_over_the_repeat_signs_of_the_column() -> None:
    first = _measure(measure_id="pg1-m1", voice_numbers=(1,))
    second = replace(
        _measure(measure_id="pg1-m2", voice_numbers=(1,)),
        repeat_marks=RepeatMarks(ends_repeat=True, ending_numbers=(1,)),
        closing_bar_line=ClosingBarLine.DOUBLE,
        jump_marks=JumpMarks(ends_at_fine=True),
    )
    assignment = PartAssignment(
        parts=_identities("P1", "P2"),
        staff_assignments=(
            _staff(system=1, staff=1, voices=(AssignedVoice(part_id=ElementId("P1")),)),
            _staff(system=1, staff=2, voices=(AssignedVoice(part_id=ElementId("P2")),)),
            _staff(system=2, staff=1, voices=(AssignedVoice(part_id=ElementId("P1")),)),
        ),
    )
    page = _page((first, _measure_in_part_two(first)), (second,))

    rest_measure = _assemble(page=page, assignment=assignment).parts[1].measures[1]

    assert rest_measure.repeat_marks == RepeatMarks(ends_repeat=True, ending_numbers=(1,))
    assert rest_measure.closing_bar_line is ClosingBarLine.DOUBLE
    assert rest_measure.jump_marks == JumpMarks(ends_at_fine=True)


@pytest.mark.parametrize(
    ("upper_line", "lower_line", "expected"),
    [
        (None, None, None),
        (None, ClosingBarLine.DOUBLE, ClosingBarLine.DOUBLE),
        (ClosingBarLine.DOUBLE, ClosingBarLine.FINAL, ClosingBarLine.FINAL),
    ],
)
def test_a_part_keeps_the_strongest_bar_line_of_its_staves(
    upper_line: ClosingBarLine | None,
    lower_line: ClosingBarLine | None,
    expected: ClosingBarLine | None,
) -> None:
    upper = replace(_measure(measure_id="pg1-m1", voice_numbers=(1,)), closing_bar_line=upper_line)
    lower = replace(
        _measure_in_part_two(upper),
        closing_bar_line=lower_line,
        jump_marks=JumpMarks(jump=JumpInstruction.DA_CAPO),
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

    score = _assemble(page=_page((upper, lower)), assignment=assignment)

    assert score.parts[0].measures[0].closing_bar_line is expected
    assert score.parts[0].measures[0].jump_marks.jump is JumpInstruction.DA_CAPO


def test_jump_marks_of_any_part_count_for_the_playing() -> None:
    first = _measure(measure_id="pg1-m1", voice_numbers=(1, 2))
    score = _assemble(page=_page((first,)), assignment=_split_assignment())
    soprano, alto = score.parts
    marked = replace(alto.measures[0], jump_marks=JumpMarks(has_segno=True))

    jumps = jump_marks_of_parts((soprano, replace(alto, measures=(marked,))))

    assert jumps == (JumpMarks(has_segno=True),)

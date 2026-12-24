from app.domain.score.basics.provenance import (
    BoundingBox,
)
from app.domain.score.basics.signatures import (
    Clef,
)
from app.domain.sheet.layout import (
    BraceGroup,
    PageLayout,
    StaffLayout,
    SystemLayout,
)
from app.llm.transcription.conversion.voiced_staff_readings import (
    staff_readings_from_output,
)
from tests.unit.llm.transcription.sample_outputs import (
    sample_multi_staff_page_output,
    sample_note_output,
    sample_rest_output,
    sample_staff_output,
)
from tests.unit.llm.transcription.sample_voiced_outputs import (
    sample_two_voice_measure_output,
    sample_voice_output,
    sample_voiced_measure_output,
    sample_voiced_page_output,
    validated_voiced,
)


def braced_layout() -> PageLayout:
    """One system of two staves joined by a brace."""
    staves = tuple(
        StaffLayout(
            staff_number=number,
            box=BoundingBox(x0=0.1, y0=0.1 * number, x1=0.9, y1=0.1 * number + 0.05),
        )
        for number in (1, 2)
    )
    brace_group = BraceGroup(first_staff_number=1, last_staff_number=2)
    system = SystemLayout(system_number=1, staves=staves, brace_groups=(brace_group,))
    return PageLayout(systems=(system,))


def test_reading_counts_two_voice_measures_and_takes_label_clef_and_brace() -> None:
    one_voice = sample_voice_output(voice_number=1, events=[sample_note_output()])
    empty_second_voice = sample_voice_output(voice_number=2, events=[])
    single_measure = sample_voiced_measure_output(voices=[one_voice, empty_second_voice])
    single_measure["clef"] = "bass"
    measures = [single_measure, sample_two_voice_measure_output()]
    staff = sample_staff_output(system_number=1, staff_number=1, measures=measures)
    staff["part_label"] = " T. B. "
    output = validated_voiced(sample_multi_staff_page_output(staves=[staff]))

    (reading,) = staff_readings_from_output(
        output=output, page_number=2, page_layout=braced_layout()
    )

    assert (reading.position.page_number, reading.position.staff_number) == (2, 1)
    assert reading.part_label == "T. B."
    assert reading.clef is Clef.BASS
    assert (reading.measure_count, reading.two_voice_measure_count) == (2, 1)
    assert reading.brace_group == BraceGroup(first_staff_number=1, last_staff_number=2)


def test_without_a_layout_clef_or_label_those_stay_empty() -> None:
    staff = sample_staff_output(system_number=1, staff_number=1, measures=[])
    output = validated_voiced(sample_multi_staff_page_output(staves=[staff]))

    (reading,) = staff_readings_from_output(output=output, page_number=1, page_layout=None)

    assert (reading.part_label, reading.clef, reading.brace_group) == (None, None, None)
    assert reading.measure_count == 0


def test_staff_in_a_system_the_layout_lacks_has_no_brace() -> None:
    staves = [
        sample_staff_output(system_number=system, staff_number=1, measures=[]) for system in (1, 2)
    ]
    output = validated_voiced(sample_multi_staff_page_output(staves=staves))

    readings = staff_readings_from_output(output=output, page_number=1, page_layout=braced_layout())

    assert [reading.brace_group is None for reading in readings] == [False, True]


def test_a_measure_of_rests_holds_no_notes() -> None:
    rest_voice = sample_voice_output(voice_number=1, events=[sample_rest_output()])
    measures = [sample_voiced_measure_output(voices=[rest_voice])]
    staff = sample_staff_output(system_number=1, staff_number=1, measures=measures)
    output = validated_voiced(sample_multi_staff_page_output(staves=[staff]))

    (reading,) = staff_readings_from_output(output=output, page_number=1, page_layout=None)

    assert (reading.measure_count, reading.measures_with_notes_count) == (1, 0)


def test_a_staff_read_without_its_notes_keeps_its_clef() -> None:
    measure = sample_voiced_measure_output(voices=[])
    measure["clef"] = "bass"
    output = validated_voiced(sample_voiced_page_output(measures=[measure]))

    (reading,) = staff_readings_from_output(output=output, page_number=1, page_layout=None)

    assert reading.clef is Clef.BASS
    assert reading.measure_count == 1

from dataclasses import replace

from app.domain.score.basics.signatures import Clef, StaffClef
from app.domain.score.model.measure import Voice
from app.domain.score.views.staff_numbers import staff_numbers_of_part
from app.exporters.musicxml.part_staves import voices_on_staff
from tests.unit.exporters.score_builders import C4, G4, measure_of, note_of, score_of

UPPER_VOICE = Voice(voice_number=1, events=(note_of(element_id="P1-pg1-m1-v1-e1", pitch=G4),))
LOWER_VOICE = Voice(
    voice_number=2, staff_number=2, events=(note_of(element_id="P1-pg1-m1-v2-e1", pitch=C4),)
)


def test_part_with_two_voices_on_one_staff_has_one_staff() -> None:
    second_voice_on_the_same_staff = replace(LOWER_VOICE, staff_number=1)
    voices = (UPPER_VOICE, second_voice_on_the_same_staff)
    part = score_of((replace(measure_of(index=0, events=()), voices=voices),)).parts[0]

    assert staff_numbers_of_part(part) == (1,)


def test_part_has_every_staff_up_to_the_highest_one_used_in_any_measure() -> None:
    first_measure = measure_of(index=0, events=())
    organ_pedal = replace(LOWER_VOICE, staff_number=3, events=())
    second_measure = replace(measure_of(index=1, events=()), voices=(organ_pedal,))
    part = score_of((first_measure, second_measure)).parts[0]

    assert staff_numbers_of_part(part) == (1, 2, 3)


def test_printed_clef_alone_shows_that_a_staff_exists() -> None:
    bass_clef_below = StaffClef(staff_number=2, clef=Clef.BASS)
    measure = replace(measure_of(index=0, events=()), printed_clefs=(bass_clef_below,))
    part = score_of((measure,)).parts[0]

    assert staff_numbers_of_part(part) == (1, 2)


def test_voices_of_a_staff_leave_out_the_other_staves() -> None:
    measure = replace(measure_of(index=0, events=()), voices=(UPPER_VOICE, LOWER_VOICE))

    assert voices_on_staff(measure=measure, staff_number=2) == (LOWER_VOICE,)

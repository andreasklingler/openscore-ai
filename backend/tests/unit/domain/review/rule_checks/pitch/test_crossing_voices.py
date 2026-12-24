from dataclasses import replace

import pytest

from app.domain.review.rule_checks.pitch.crossing_voices import (
    check_crossing_voices,
)
from app.domain.score.basics.duration import (
    Duration,
    NoteValue,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.signatures import (
    TimeSignature,
)
from app.domain.score.instruments.voice_type import (
    VoiceLineType,
    VoiceType,
)
from app.domain.score.model.events import (
    Note,
)
from app.domain.score.model.measure import (
    Measure,
    Voice,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.unit.domain.review.rule_checks.score_builders import context_of, full_measure

A_4 = Pitch(step=Step.A, alteration=0, octave=4)
E_4 = Pitch(step=Step.E, alteration=0, octave=4)
QUARTER = Duration(note_value=NoteValue.QUARTER)

SOPRANO_AND_ALTO = (
    VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO),
    VoiceLineType(voice_number=2, voice_type=VoiceType.ALTO),
)


def quarter_voice(*, voice_id: str, voice_number: int, pitches: tuple[Pitch, ...]) -> Voice:
    template = full_measure(0).voices[0].events[0]
    assert isinstance(template, Note)
    events = tuple(
        replace(
            template,
            element_id=element_id_from_text(f"{voice_id}-e{number}"),
            pitch=pitch,
            duration=QUARTER,
        )
        for number, pitch in enumerate(pitches, start=1)
    )
    return Voice(voice_number=voice_number, events=events)


def joint_measure(*, upper: tuple[Pitch, ...], lower: tuple[Pitch, ...]) -> Measure:
    upper_voice = quarter_voice(voice_id="P1-pg1-m1-v1", voice_number=1, pitches=upper)
    lower_voice = quarter_voice(voice_id="P1-pg1-m1-v2", voice_number=2, pitches=lower)
    return replace(full_measure(0), voices=(upper_voice, lower_voice))


def joint_score(measure: Measure) -> Score:
    part = Part(
        element_id=element_id_from_text("P1"),
        name="S/A",
        voice_line_types=SOPRANO_AND_ALTO,
        measures=(measure,),
    )
    return Score(parts=(part,))


def split_part(*, part_id: str, partner_id: str, pitch: Pitch) -> Part:
    measure_id = f"{part_id}-pg1-m1"
    voice = quarter_voice(voice_id=f"{measure_id}-v1", voice_number=1, pitches=(pitch,) * 4)
    measure = replace(full_measure(0), element_id=element_id_from_text(measure_id), voices=(voice,))
    return Part(
        element_id=element_id_from_text(part_id),
        name=part_id,
        shares_staff_with=element_id_from_text(partner_id),
        measures=(measure,),
    )


def test_a_lower_voice_above_for_two_beats_is_reported_on_the_measure() -> None:
    measure = joint_measure(upper=(E_4, E_4, A_4, A_4), lower=(A_4, A_4, E_4, E_4))

    (issue,) = check_crossing_voices(context_of(joint_score(measure)))

    assert issue.target_id == measure.element_id


def test_a_crossing_of_one_beat_is_allowed() -> None:
    measure = joint_measure(upper=(E_4, A_4, E_4, A_4), lower=(A_4, E_4, A_4, E_4))

    assert check_crossing_voices(context_of(joint_score(measure))) == ()


def test_voices_in_unison_do_not_cross() -> None:
    measure = joint_measure(upper=(E_4,) * 4, lower=(E_4,) * 4)

    assert check_crossing_voices(context_of(joint_score(measure))) == ()


def test_the_voices_of_a_part_that_is_not_joint_may_cross() -> None:
    measure = joint_measure(upper=(E_4,) * 4, lower=(A_4,) * 4)
    score = joint_score(measure)
    piano = replace(score.parts[0], voice_line_types=())

    assert check_crossing_voices(context_of(replace(score, parts=(piano,)))) == ()


def test_the_first_part_of_a_split_staff_is_the_upper_voice() -> None:
    soprano = split_part(part_id="P1", partner_id="P2", pitch=E_4)
    alto = split_part(part_id="P2", partner_id="P1", pitch=A_4)

    (issue,) = check_crossing_voices(context_of(Score(parts=(soprano, alto))))

    assert issue.target_id == soprano.measures[0].element_id


def test_two_crossed_beats_with_a_break_between_are_allowed() -> None:
    measure = joint_measure(upper=(E_4, E_4, E_4, E_4), lower=(A_4, E_4, A_4, E_4))

    assert check_crossing_voices(context_of(joint_score(measure))) == ()


def test_a_measure_without_a_time_signature_is_skipped() -> None:
    measure = joint_measure(upper=(E_4,) * 4, lower=(A_4,) * 4)
    unsigned = replace(measure, printed_time_signature=None)

    assert check_crossing_voices(context_of(joint_score(unsigned))) == ()


@pytest.mark.parametrize(("lower_pitches", "issue_count"), [(3, 0), (4, 1)])
def test_in_six_eight_a_beat_is_a_dotted_quarter(lower_pitches: int, issue_count: int) -> None:
    eighth = Duration(note_value=NoteValue.EIGHTH)
    measure = joint_measure(
        upper=(E_4,) * 6, lower=(A_4,) * lower_pitches + (E_4,) * (6 - lower_pitches)
    )
    voices = tuple(
        replace(voice, events=tuple(replace(event, duration=eighth) for event in voice.events))
        for voice in measure.voices
    )
    six_eight = TimeSignature(beats=6, beat_unit=8)
    compound = replace(measure, voices=voices, printed_time_signature=six_eight)

    issues = check_crossing_voices(context_of(joint_score(compound)))

    assert len(issues) == issue_count

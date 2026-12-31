"""Voices that leave their usual range."""

from dataclasses import replace

from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.derived.range_warnings import range_warnings
from app.domain.score.derived.transposed_score import transposed_score
from app.domain.score.instruments.voice_type import VoiceLineType, VoiceType
from app.domain.score.model.measure import Voice
from app.domain.score.model.score import Score
from tests.support.sample_part_scores import PartNotes, score_of_parts


def soprano_score(steps: str) -> Score:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=(steps,)))
    soprano = replace(score.parts[0], voice_type=VoiceType.SOPRANO)
    return replace(score, parts=(soprano,))


def test_a_voice_moved_below_its_range_is_named_with_its_lowest_note() -> None:
    score = soprano_score("C")

    moved = transposed_score(score=score, semitones=-6)

    assert range_warnings(moved) == ("Soprano goes down to F♯3, below its usual range.",)


def test_a_voice_within_its_range_is_not_warned_about() -> None:
    score = soprano_score("CG")

    assert range_warnings(score) == ()


def test_each_voice_of_a_shared_part_is_checked_against_its_own_range() -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Women", measures=("C",)))
    (part,) = score.parts
    measure = part.measures[0]
    (soprano_voice,) = measure.voices
    high_note = replace(
        soprano_voice.events[0],
        element_id=element_id_from_text("P1-high"),
        pitch=Pitch(step=Step.A, alteration=0, octave=5),
    )
    alto_voice = Voice(voice_number=2, events=(high_note,))
    measure = replace(measure, voices=(soprano_voice, alto_voice))
    line_types = (
        VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO),
        VoiceLineType(voice_number=2, voice_type=VoiceType.ALTO),
    )
    shared = replace(part, measures=(measure,), voice_line_types=line_types)

    warnings = range_warnings(replace(score, parts=(shared,)))

    assert warnings == ("The alto in Women goes up to A5, above its usual range.",)


def test_an_instrument_that_may_be_written_transposed_is_not_warned_about() -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Tuba", measures=("C",)))
    tuba = replace(score.parts[0], instrument=Instrument.TUBA)

    assert range_warnings(replace(score, parts=(tuba,))) == ()

"""Voices that leave their usual range."""

from dataclasses import replace

from app.domain.score.derived.range_warnings import range_warnings
from app.domain.score.derived.transposed_score import transposed_score
from app.domain.score.instruments.voice_type import VoiceType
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

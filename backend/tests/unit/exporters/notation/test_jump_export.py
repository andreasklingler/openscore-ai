"""D.C., D.S., Fine, segno and coda in the MusicXML export."""

from dataclasses import replace
from xml.etree import ElementTree

from app.domain.score.marks.jumps import (
    JumpInstruction,
    JumpMarks,
)
from app.exporters.notation.music21_export import (
    MidiSettings,
    midi_from_score,
    musicxml_from_score,
)
from tests.unit.exporters.score_builders import full_measure_rest_of, measure_of, score_of


def test_the_signs_and_instructions_are_written() -> None:
    marks = [
        JumpMarks(has_segno=True, leaves_for_coda=True),
        JumpMarks(ends_at_fine=True, jump=JumpInstruction.DAL_SEGNO_AL_CODA),
        JumpMarks(starts_coda=True),
    ]
    measures = tuple(
        replace(
            measure_of(index=index, events=(full_measure_rest_of(f"P1-pg1-m{index + 1}-v1-e1"),)),
            jump_marks=jump_marks,
        )
        for index, jump_marks in enumerate(marks)
    )
    score = score_of(measures)

    root = ElementTree.fromstring(musicxml_from_score(score))  # noqa: S314 - our own output

    assert len(list(root.iter("segno"))) == 1
    assert len(list(root.iter("coda"))) == 1
    assert [words.text for words in root.iter("words")] == ["To Coda", "Fine", "D.S. al Coda"]
    settings = MidiSettings(tempo_in_quarter_notes_per_minute=120, general_midi_program=0)
    assert midi_from_score(score=score, settings=settings)

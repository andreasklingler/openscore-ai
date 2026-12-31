"""One part written for another instrument."""

from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.signatures import Clef, KeySignature
from app.domain.score.derived.instrument_part import InstrumentChoice, part_for_instrument
from app.domain.score.instruments.transposition import concert_pitch
from app.domain.score.model.events import notes_of_event
from tests.support.sample_part_scores import PartNotes, score_of_parts

MIDDLE_C = Pitch(step=Step.C, alteration=0, octave=4)


def test_a_clarinet_in_b_flat_reads_a_tone_higher_and_sounds_the_same() -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("C",)))

    part = part_for_instrument(part=score.parts[0], choice=InstrumentChoice.CLARINET_IN_B_FLAT)

    (note,) = notes_of_event(part.measures[0].voices[0].events[0])
    assert note.pitch == Pitch(step=Step.D, alteration=0, octave=4)
    assert concert_pitch(note.pitch, transposition=part.transposition) == MIDDLE_C
    assert part.measures[0].printed_key_signature == KeySignature(fifths=2)
    assert part.name == "Soprano for clarinet in B♭"


def test_a_cello_reads_the_same_notes_in_the_bass_clef() -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Alto", measures=("C", "C")))

    part = part_for_instrument(part=score.parts[0], choice=InstrumentChoice.CELLO)

    (note,) = notes_of_event(part.measures[0].voices[0].events[0])
    assert note.pitch == MIDDLE_C
    assert [clef.clef for clef in part.measures[0].printed_clefs] == [Clef.BASS]
    assert part.measures[1].printed_clefs == ()

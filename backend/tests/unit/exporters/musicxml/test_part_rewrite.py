import re
from collections.abc import Iterable
from dataclasses import replace

from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.pitch import Pitch
from app.domain.score.model.events import Event
from app.domain.score.model.measure import Voice
from app.domain.score.model.score import Part, Score
from app.exporters.musicxml.music21_export import musicxml_from_score
from app.exporters.musicxml.part_rewrite import WrittenScore, musicxml_from_earlier_writing
from tests.unit.domain.sample_elements import sample_measure
from tests.unit.exporters.score_builders import C4, D4, E4, F_SHARP_4, note_of, tied_note_of

RANDOM_ID = re.compile(rb'"[PI][0-9a-f]{32}"')


def part_of(
    *, part_id: str, bars: Iterable[tuple[Event, ...]], instrument: Instrument | None = None
) -> Part:
    measures = tuple(
        replace(
            sample_measure(element_id=f"{part_id}-pg1-m{index + 1}", index=index),
            voices=(Voice(voice_number=1, events=events),),
        )
        for index, events in enumerate(bars)
    )
    return Part(
        element_id=element_id_from_text(part_id),
        name=part_id,
        instrument=instrument,
        measures=measures,
    )


def two_part_score(*, first_note_of_second_bar: Event) -> Score:
    soprano = part_of(
        part_id="P1",
        bars=(
            (tied_note_of(element_id="P1-pg1-m1-v1-e1", pitch=F_SHARP_4),),
            (first_note_of_second_bar, note_of(element_id="P1-pg1-m2-v1-e2", pitch=F_SHARP_4)),
        ),
    )
    trumpet = part_of(
        part_id="P2",
        bars=(
            (note_of(element_id="P2-pg1-m1-v1-e1", pitch=C4),),
            (note_of(element_id="P2-pg1-m2-v1-e1", pitch=D4),),
        ),
        instrument=Instrument.TRUMPET,
    )
    return Score(parts=(soprano, trumpet))


def without_random_ids(musicxml: bytes) -> bytes:
    """music21 makes up new part and instrument ids on every writing."""
    return RANDOM_ID.sub(b'"id"', musicxml)


def test_a_changed_part_is_written_as_in_a_whole_new_file() -> None:
    before = two_part_score(
        first_note_of_second_bar=note_of(element_id="P1-pg1-m2-v1-e1", pitch=F_SHARP_4)
    )
    after = two_part_score(first_note_of_second_bar=note_of(element_id="P1-pg1-m2-v1-e1", pitch=E4))
    earlier = WrittenScore(score=before, musicxml=musicxml_from_score(before))

    rewritten = musicxml_from_earlier_writing(earlier=earlier, score=after)

    assert without_random_ids(rewritten) == without_random_ids(musicxml_from_score(after))


def test_an_unchanged_score_keeps_the_earlier_file() -> None:
    score = two_part_score(first_note_of_second_bar=note_of(element_id="P1-pg1-m2-v1-e1", pitch=E4))
    earlier = WrittenScore(score=score, musicxml=musicxml_from_score(score))

    assert musicxml_from_earlier_writing(earlier=earlier, score=score) == earlier.musicxml


def two_staff_score(*, lower_pitch: Pitch) -> Score:
    """A two-staff piano part with an instrument, below a flute."""
    flute = part_of(part_id="P1", bars=((note_of(element_id="P1-pg1-m1-v1-e1", pitch=C4),),))
    upper = Voice(voice_number=1, events=(note_of(element_id="P2-pg1-m1-v1-e1", pitch=E4),))
    lower = Voice(
        voice_number=2,
        staff_number=2,
        events=(note_of(element_id="P2-pg1-m1-v2-e1", pitch=lower_pitch),),
    )
    measure = replace(sample_measure(element_id="P2-pg1-m1", index=0), voices=(upper, lower))
    piano = Part(
        element_id=element_id_from_text("P2"),
        name="Piano",
        instrument=Instrument.PIANO,
        measures=(measure,),
    )
    return Score(parts=(flute, piano))


def test_a_changed_two_staff_part_is_written_as_in_a_whole_new_file() -> None:
    before = two_staff_score(lower_pitch=C4)
    after = two_staff_score(lower_pitch=D4)
    earlier = WrittenScore(score=before, musicxml=musicxml_from_score(before))

    rewritten = musicxml_from_earlier_writing(earlier=earlier, score=after)

    assert without_random_ids(rewritten) == without_random_ids(musicxml_from_score(after))


def test_a_new_title_writes_the_whole_file() -> None:
    before = two_staff_score(lower_pitch=C4)
    after = replace(before, title="Ave")
    earlier = WrittenScore(score=before, musicxml=musicxml_from_score(before))

    rewritten = musicxml_from_earlier_writing(earlier=earlier, score=after)

    assert without_random_ids(rewritten) == without_random_ids(musicxml_from_score(after))

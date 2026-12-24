from fractions import Fraction

from app.domain.comparison.mark_comparison import (
    ComparedMark,
    MarkCategory,
)
from app.domain.comparison.score_comparison import (
    ComparedEvent,
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceInMeasure,
    ComparedVoiceLine,
    compare_scores,
)
from app.domain.comparison.singer_lines import (
    compared_score_per_singer,
    compared_scores_per_singer,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.basics.score_position import (
    ScorePosition,
)


def _note(step: Step) -> ComparedEvent:
    pitch = Pitch(step=step, alteration=0, octave=4)
    return ComparedEvent(kind=ComparedEventKind.NOTE, pitch=pitch, length=Fraction(1, 4))


def _line(*, voice_number: int, steps_by_measure: dict[int, Step]) -> ComparedVoiceLine:
    measures = tuple(
        ComparedVoiceInMeasure(measure_index=index, events=(_note(step),))
        for index, step in steps_by_measure.items()
    )
    return ComparedVoiceLine(voice_number=voice_number, measures=measures)


def _score(*parts: ComparedPart) -> ComparedScore:
    return ComparedScore(measure_count=3, parts=parts)


def _shared_part(*, marks: tuple[ComparedMark, ...] = ()) -> ComparedPart:
    """S/A on one staff: two voices in measures 1 and 2, unison in measure 3."""
    upper = _line(voice_number=1, steps_by_measure={0: Step.E, 1: Step.F, 2: Step.G})
    lower = _line(voice_number=2, steps_by_measure={0: Step.C, 1: Step.D})
    return ComparedPart(name="S/A", voice_lines=(upper, lower), marks=marks)


def test_a_shared_staff_gives_each_singer_a_part_and_unison_goes_to_both() -> None:
    per_singer = compared_score_per_singer(_score(_shared_part()))

    assert [part.name for part in per_singer.parts] == ["S/A, voice 1", "S/A, voice 2"]
    steps_per_singer = [
        [event.pitch.step for event in part.voice_lines[0].events() if event.pitch is not None]
        for part in per_singer.parts
    ]
    assert steps_per_singer == [[Step.E, Step.F, Step.G], [Step.C, Step.D, Step.G]]


def test_a_shared_staff_compares_equal_to_two_split_parts() -> None:
    soprano = ComparedPart(
        name="Soprano",
        voice_lines=(_line(voice_number=1, steps_by_measure={0: Step.E, 1: Step.F, 2: Step.G}),),
    )
    alto = ComparedPart(
        name="Alto",
        voice_lines=(_line(voice_number=1, steps_by_measure={0: Step.C, 1: Step.D, 2: Step.G}),),
    )

    comparison = compare_scores(
        transcribed=compared_score_per_singer(_score(soprano, alto)),
        answer_key=compared_score_per_singer(_score(_shared_part())),
    )

    assert comparison.event_counts().edit_distance == 0
    assert comparison.event_counts().answer_key_event_count == 6


def test_a_mark_of_the_staff_goes_to_both_singers_and_a_note_mark_to_its_own() -> None:
    first_beat = ScorePosition(measure_index=0, offset=Fraction(0))
    unison_beat = ScorePosition(measure_index=2, offset=Fraction(0))
    dynamic = ComparedMark(category=MarkCategory.DYNAMIC, position=first_beat, value="f")
    accent = ComparedMark(
        category=MarkCategory.ARTICULATION, position=first_beat, value="accent", voice_number=2
    )
    unison_accent = ComparedMark(
        category=MarkCategory.ARTICULATION, position=unison_beat, value="accent", voice_number=1
    )

    per_singer = compared_score_per_singer(
        _score(_shared_part(marks=(dynamic, accent, unison_accent)))
    )

    upper, lower = per_singer.parts
    assert upper.marks == (dynamic, unison_accent)
    assert lower.marks == (dynamic, accent, unison_accent)


def test_a_part_with_two_voices_in_few_measures_stays_one_part() -> None:
    upper = _line(voice_number=1, steps_by_measure={0: Step.E, 1: Step.F, 2: Step.G})
    lower = _line(voice_number=2, steps_by_measure={0: Step.C})
    part = ComparedPart(name="Flute", voice_lines=(upper, lower))

    assert compared_score_per_singer(_score(part)).parts == (part,)


def test_a_keyboard_part_on_two_staves_stays_one_part() -> None:
    right = _line(voice_number=1, steps_by_measure={0: Step.E})
    left = _line(voice_number=2, steps_by_measure={0: Step.C})
    part = ComparedPart(name="Organ", voice_lines=(right, left), staff_count=2)

    assert compared_score_per_singer(_score(part)).parts == (part,)


def _mostly_unison_part(*, name: str) -> ComparedPart:
    """Two voices in one of three measures: not shared by its voices alone."""
    upper = _line(voice_number=1, steps_by_measure={0: Step.E, 1: Step.F, 2: Step.G})
    lower = _line(voice_number=2, steps_by_measure={0: Step.C})
    return ComparedPart(name=name, voice_lines=(upper, lower))


def _single_voice_part(*, name: str, is_split_half: bool = False) -> ComparedPart:
    line = _line(voice_number=1, steps_by_measure={0: Step.E, 1: Step.F, 2: Step.G})
    return ComparedPart(name=name, voice_lines=(line,), is_split_half=is_split_half)


def test_a_part_named_after_two_singers_is_shared() -> None:
    per_singer = compared_score_per_singer(_score(_mostly_unison_part(name="S A")))

    assert len(per_singer.parts) == 2


def test_a_staff_split_on_one_side_is_split_on_the_other() -> None:
    split = _score(
        _single_voice_part(name="Soprano", is_split_half=True),
        _single_voice_part(name="Alto", is_split_half=True),
        _single_voice_part(name="Tenor"),
    )
    answer_key = _score(_mostly_unison_part(name="Women"), _single_voice_part(name="Tenor"))

    pair = compared_scores_per_singer(transcribed=split, answer_key=answer_key)

    assert [part.name for part in pair.answer_key.parts] == [
        "Women, voice 1",
        "Women, voice 2",
        "Tenor",
    ]
    assert len(pair.transcribed.parts) == 3


def test_two_joint_staves_are_decided_together() -> None:
    mostly_shared = _score(_shared_part())
    mostly_unison = _score(_mostly_unison_part(name="Women"))

    pair = compared_scores_per_singer(transcribed=mostly_unison, answer_key=mostly_shared)

    assert len(pair.transcribed.parts) == len(pair.answer_key.parts) == 2


def test_a_shared_staff_is_paired_with_two_separate_parts_of_the_other_side() -> None:
    shared = _score(_shared_part())
    separate = _score(_single_voice_part(name="Soprano"), _single_voice_part(name="Alto"))

    ours_shared = compared_scores_per_singer(transcribed=shared, answer_key=separate)
    theirs_shared = compared_scores_per_singer(transcribed=separate, answer_key=shared)

    assert len(ours_shared.transcribed.parts) == len(ours_shared.answer_key.parts) == 2
    assert len(theirs_shared.transcribed.parts) == len(theirs_shared.answer_key.parts) == 2


def test_a_short_divisi_of_one_singer_does_not_split_their_part() -> None:
    split = _score(
        _single_voice_part(name="Soprano", is_split_half=True),
        _single_voice_part(name="Alto", is_split_half=True),
    )
    for name in ("Soprano", "Part 1"):
        answer_key = _score(_mostly_unison_part(name=name), _single_voice_part(name="Alto"))

        pair = compared_scores_per_singer(transcribed=split, answer_key=answer_key)

        assert [part.name for part in pair.answer_key.parts] == [name, "Alto"]


def test_a_divisi_part_named_after_one_singer_stays_whole_beside_an_extra_part() -> None:
    split = _score(
        _single_voice_part(name="Soprano", is_split_half=True),
        _single_voice_part(name="Alto", is_split_half=True),
        _single_voice_part(name="Extra"),
    )
    answer_key = _score(_mostly_unison_part(name="Soprano"), _single_voice_part(name="Alto"))

    pair = compared_scores_per_singer(transcribed=split, answer_key=answer_key)

    assert [part.name for part in pair.answer_key.parts] == ["Soprano", "Alto"]

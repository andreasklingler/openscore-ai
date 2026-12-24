from dataclasses import replace
from fractions import Fraction

import pytest

from app.domain.comparison.part_mapping_comparison import (
    ComparedSystem,
    PartMappingComparison,
    compare_part_mapping,
    compared_systems_from_score,
)
from app.domain.comparison.score_comparison import (
    ComparedEvent,
    ComparedEventKind,
    ComparedPart,
    ComparedScore,
    ComparedVoiceInMeasure,
    ComparedVoiceLine,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.pitch import (
    Pitch,
    Step,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from app.domain.shared.validation import (
    InvalidDomainValueError,
)
from tests.unit.domain.sample_elements import sample_measure

QUARTER_LENGTH = Fraction(1, 4)
HIGH_NOTE = ComparedEvent(
    kind=ComparedEventKind.NOTE,
    pitch=Pitch(step=Step.G, alteration=0, octave=5),
    length=QUARTER_LENGTH,
)
LOW_NOTE = ComparedEvent(
    kind=ComparedEventKind.NOTE,
    pitch=Pitch(step=Step.C, alteration=0, octave=3),
    length=QUARTER_LENGTH,
)
QUARTER_REST = ComparedEvent(kind=ComparedEventKind.REST, pitch=None, length=QUARTER_LENGTH)
FIRST_SYSTEM = ComparedSystem(page_number=1, system_number=1, measure_indexes=(0,))
SECOND_SYSTEM = ComparedSystem(page_number=1, system_number=2, measure_indexes=(1,))


def _part(*, name: str, events_per_measure: tuple[ComparedEvent, ...]) -> ComparedPart:
    """A one-voice part with one event in each measure."""
    measures = tuple(
        ComparedVoiceInMeasure(measure_index=measure_index, events=(event,))
        for measure_index, event in enumerate(events_per_measure)
    )
    voice_line = ComparedVoiceLine(voice_number=1, measures=measures)
    return ComparedPart(name=name, voice_lines=(voice_line,))


def _score(*parts: ComparedPart) -> ComparedScore:
    return ComparedScore(measure_count=2, parts=parts)


SOPRANO = _part(name="Soprano", events_per_measure=(HIGH_NOTE, HIGH_NOTE))
BASS = _part(name="Bass", events_per_measure=(LOW_NOTE, LOW_NOTE))
ANSWER_KEY = _score(SOPRANO, BASS)


# ComparedSystem


def test_compared_system_rejects_a_system_without_measures() -> None:
    with pytest.raises(InvalidDomainValueError, match="at least one measure"):
        ComparedSystem(page_number=1, system_number=1, measure_indexes=())


def test_compared_system_rejects_measures_out_of_order() -> None:
    with pytest.raises(InvalidDomainValueError, match="measure indexes must be increasing"):
        ComparedSystem(page_number=1, system_number=1, measure_indexes=(2, 1))


def test_compared_system_rejects_a_negative_measure_index() -> None:
    with pytest.raises(InvalidDomainValueError, match="measure_indexes"):
        ComparedSystem(page_number=1, system_number=1, measure_indexes=(-1, 0))


def test_compared_system_rejects_page_number_zero() -> None:
    with pytest.raises(InvalidDomainValueError, match="page_number"):
        ComparedSystem(page_number=0, system_number=1, measure_indexes=(0,))


# compared_systems_from_score


def _measure_read_from(*, index: int, page_number: int, system_number: int | None) -> Measure:
    measure = sample_measure(element_id=f"P1-pg{page_number}-m{index + 1}", index=index)
    provenance = replace(measure.provenance, page_number=page_number, system_number=system_number)
    return replace(measure, provenance=provenance)


def test_compared_systems_group_neighbouring_measures_of_the_same_page_and_system() -> None:
    measures = (
        _measure_read_from(index=0, page_number=1, system_number=1),
        _measure_read_from(index=1, page_number=1, system_number=1),
        _measure_read_from(index=2, page_number=1, system_number=2),
        _measure_read_from(index=3, page_number=2, system_number=1),
    )
    part = Part(element_id=element_id_from_text("P1"), name="Soprano", measures=measures)

    systems = compared_systems_from_score(Score(parts=(part,)))

    assert systems == (
        ComparedSystem(page_number=1, system_number=1, measure_indexes=(0, 1)),
        ComparedSystem(page_number=1, system_number=2, measure_indexes=(2,)),
        ComparedSystem(page_number=2, system_number=1, measure_indexes=(3,)),
    )


def test_compared_systems_count_a_page_without_system_numbers_as_one_system() -> None:
    measures = (
        _measure_read_from(index=0, page_number=1, system_number=None),
        _measure_read_from(index=1, page_number=1, system_number=None),
    )
    part = Part(element_id=element_id_from_text("P1"), name="Melody", measures=measures)

    systems = compared_systems_from_score(Score(parts=(part,)))

    assert systems == (ComparedSystem(page_number=1, system_number=None, measure_indexes=(0, 1)),)


# compare_part_mapping


def test_parts_read_in_the_right_places_are_mapped_right_on_every_system() -> None:
    comparison = compare_part_mapping(
        transcribed=ANSWER_KEY, answer_key=ANSWER_KEY, systems=(FIRST_SYSTEM, SECOND_SYSTEM)
    )

    assert comparison == PartMappingComparison(system_count=2, wrongly_mapped_systems=())
    assert comparison.correctly_mapped_system_count() == 2


def test_a_part_mapping_is_still_right_when_a_note_is_misread() -> None:
    misread_soprano = _part(name="Soprano", events_per_measure=(QUARTER_REST, HIGH_NOTE))
    transcribed = _score(misread_soprano, BASS)

    comparison = compare_part_mapping(
        transcribed=transcribed, answer_key=ANSWER_KEY, systems=(FIRST_SYSTEM, SECOND_SYSTEM)
    )

    assert comparison.wrongly_mapped_systems == ()


def test_staves_swapped_in_one_system_make_only_that_system_wrong() -> None:
    swapped_soprano = _part(name="Soprano", events_per_measure=(HIGH_NOTE, LOW_NOTE))
    swapped_bass = _part(name="Bass", events_per_measure=(LOW_NOTE, HIGH_NOTE))
    transcribed = _score(swapped_soprano, swapped_bass)

    comparison = compare_part_mapping(
        transcribed=transcribed, answer_key=ANSWER_KEY, systems=(FIRST_SYSTEM, SECOND_SYSTEM)
    )

    assert comparison.wrongly_mapped_systems == (SECOND_SYSTEM,)
    assert comparison.correctly_mapped_system_count() == 1


def test_every_system_is_wrong_when_the_number_of_parts_differs() -> None:
    transcribed = _score(SOPRANO)

    comparison = compare_part_mapping(
        transcribed=transcribed, answer_key=ANSWER_KEY, systems=(FIRST_SYSTEM, SECOND_SYSTEM)
    )

    assert comparison.wrongly_mapped_systems == (FIRST_SYSTEM, SECOND_SYSTEM)


def test_parts_that_look_alike_in_a_system_count_as_mapped_right() -> None:
    resting = _part(name="Alto", events_per_measure=(QUARTER_REST, QUARTER_REST))
    answer_key = _score(resting, replace(resting, name="Tenor"))

    comparison = compare_part_mapping(
        transcribed=answer_key, answer_key=answer_key, systems=(FIRST_SYSTEM,)
    )

    assert comparison.correctly_mapped_system_count() == 1


def test_a_quick_part_read_almost_empty_is_still_mapped_right() -> None:
    # Eight quick soprano notes over two slow alto notes. The AI read only one soprano note:
    # that staff alone is closer to the alto (distance 2) than to the soprano (7), but as a
    # whole the given mapping (7 + 0) beats the swap (2 + 8).
    quick_soprano = ComparedPart(
        name="Soprano",
        voice_lines=(
            ComparedVoiceLine(
                voice_number=1,
                measures=(ComparedVoiceInMeasure(measure_index=0, events=(HIGH_NOTE,) * 8),),
            ),
        ),
    )
    slow_alto = ComparedPart(
        name="Alto",
        voice_lines=(
            ComparedVoiceLine(
                voice_number=1,
                measures=(ComparedVoiceInMeasure(measure_index=0, events=(LOW_NOTE,) * 2),),
            ),
        ),
    )
    soprano_read_almost_empty = _part(name="Soprano", events_per_measure=(HIGH_NOTE,))

    comparison = compare_part_mapping(
        transcribed=_score(soprano_read_almost_empty, slow_alto),
        answer_key=_score(quick_soprano, slow_alto),
        systems=(FIRST_SYSTEM,),
    )

    assert comparison.wrongly_mapped_systems == ()

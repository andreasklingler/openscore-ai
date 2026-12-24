from dataclasses import replace

import pytest

from app.domain.review.rule_checks.structure.part_signatures import (
    check_part_signatures,
)
from app.domain.score.basics.element_id import (
    element_id_from_text,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.score.basics.signatures import (
    KeySignature,
    TimeSignature,
)
from app.domain.score.instruments.transposition import (
    Transposition,
)
from app.domain.score.model.measure import (
    Measure,
)
from app.domain.score.model.score import (
    Part,
    Score,
)
from tests.unit.domain.review.rule_checks.score_builders import context_of, full_measure

THREE_FOUR = TimeSignature(beats=3, beat_unit=4)


def part_of(*, part_id: str, key: int = 0, instrument: Instrument | None = None) -> Part:
    """Two bars of 4/4 in the key with that many sharps."""
    measures: list[Measure] = []
    for index in range(2):
        template = full_measure(index)
        measures.append(
            replace(
                template,
                element_id=element_id_from_text(f"{part_id}-pg1-m{index + 1}"),
                printed_time_signature=TimeSignature(beats=4, beat_unit=4) if index == 0 else None,
                printed_key_signature=KeySignature(fifths=key) if index == 0 else None,
                voices=(replace(template.voices[0], events=()),),
            )
        )
    return Part(
        element_id=element_id_from_text(part_id),
        name=part_id,
        instrument=instrument,
        measures=tuple(measures),
    )


def test_parts_in_the_same_time_and_key_have_no_issues() -> None:
    score = Score(parts=(part_of(part_id="P1"), part_of(part_id="P2")))

    assert check_part_signatures(context_of(score)) == ()


def test_a_part_in_another_time_is_reported_once_where_it_starts() -> None:
    alto = part_of(part_id="P2")
    first_bar = replace(alto.measures[0], printed_time_signature=THREE_FOUR)
    alto = replace(alto, measures=(first_bar, alto.measures[1]))
    score = Score(parts=(part_of(part_id="P1"), alto))

    (issue,) = check_part_signatures(context_of(score))

    assert issue.target_id == first_bar.element_id
    assert issue.message == "P2 is in 3/4 time here, but other parts are in 4/4."


def test_the_part_that_differs_from_most_is_named() -> None:
    score = Score(
        parts=(part_of(part_id="P1", key=1), part_of(part_id="P2"), part_of(part_id="P3"))
    )

    (issue,) = check_part_signatures(context_of(score))

    assert issue.target_id == score.parts[0].measures[0].element_id


def test_an_instrument_part_may_be_written_in_another_key() -> None:
    clarinet = part_of(part_id="P2", key=2, instrument=Instrument.CLARINET)
    score = Score(parts=(part_of(part_id="P1"), clarinet))

    assert check_part_signatures(context_of(score)) == ()


def test_a_second_part_that_starts_to_differ_later_is_reported_too() -> None:
    bass = part_of(part_id="P4")
    later_bar = replace(bass.measures[1], printed_key_signature=KeySignature(fifths=2))
    bass = replace(bass, measures=(bass.measures[0], later_bar))
    soprano = part_of(part_id="P1", key=1)
    score = Score(parts=(soprano, part_of(part_id="P2"), part_of(part_id="P3"), bass))

    issues = check_part_signatures(context_of(score))

    assert [issue.target_id for issue in issues] == [
        soprano.measures[0].element_id,
        later_bar.element_id,
    ]


B_FLAT_DOWN = Transposition(diatonic_steps=-1, semitones=-2)


def transposing_part(*, key: int, instrument: Instrument = Instrument.CLARINET) -> Part:
    part = part_of(part_id="P2", key=key, instrument=instrument)
    return replace(part, transposition=B_FLAT_DOWN)


@pytest.mark.parametrize(
    ("sung_key", "written_key", "instrument"),
    [
        (0, 2, Instrument.CLARINET),
        (-2, 0, Instrument.CLARINET),
        # Six sharps sound like the six flats of the singers.
        (-6, -4, Instrument.CLARINET),
        (6, -4, Instrument.CLARINET),
        # Written 6 flats sound like 8, that is 4 sharps.
        (4, -6, Instrument.CLARINET),
        # A trumpet part is often written without a key.
        (3, 0, Instrument.TRUMPET),
    ],
)
def test_a_transposing_part_in_the_fitting_key_has_no_issue(
    sung_key: int, written_key: int, instrument: Instrument
) -> None:
    parts = (
        part_of(part_id="P1", key=sung_key),
        transposing_part(key=written_key, instrument=instrument),
    )

    assert check_part_signatures(context_of(Score(parts=parts))) == ()


def test_a_transposing_part_that_sounds_in_another_key_is_reported() -> None:
    parts = (part_of(part_id="P1", key=0), transposing_part(key=0))

    (issue,) = check_part_signatures(context_of(Score(parts=parts)))

    assert "sounds in a key of 2 flats here, but other parts have" in issue.message

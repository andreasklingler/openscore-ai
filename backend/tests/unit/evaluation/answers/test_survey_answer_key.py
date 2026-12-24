import pytest

from app.domain.score.basics.instrument import (
    Instrument,
)
from app.domain.sheet.sheet_survey import (
    PerformerKind,
)
from app.evaluation.answers.survey_answer_key import (
    survey_expectation_from_answer_key,
)


def _answer_key(*, header: str, part_names: tuple[str, ...]) -> bytes:
    score_parts = "".join(
        f'<score-part id="P{number}"><part-name>{name}</part-name></score-part>'
        for number, name in enumerate(part_names, start=1)
    )
    parts = "".join(
        f'<part id="P{number}"><measure number="1"/></part>'
        for number in range(1, len(part_names) + 1)
    )
    return (
        f'<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0">{header}'
        f"<part-list>{score_parts}</part-list>{parts}</score-partwise>"
    ).encode()


def test_title_composer_singers_and_instruments_are_read() -> None:
    header = (
        "<work><work-title>Ave verum</work-title></work>"
        '<identification><creator type="composer">Mozart</creator></identification>'
    )

    expectation = survey_expectation_from_answer_key(
        _answer_key(header=header, part_names=("S. A.", "Orgel"))
    )

    assert (expectation.title, expectation.composer) == ("Ave verum", "Mozart")
    assert expectation.performers == (PerformerKind.VOICE, PerformerKind.VOICE, Instrument.ORGAN)


def test_musescore_placeholders_count_as_empty() -> None:
    header = (
        "<work><work-title>Untitled score</work-title></work>"
        '<identification><creator type="composer">Composer / arranger</creator></identification>'
    )

    expectation = survey_expectation_from_answer_key(
        _answer_key(header=header, part_names=("Sopran",))
    )

    assert (expectation.title, expectation.composer) == (None, None)


@pytest.mark.parametrize(
    ("part_name", "performer"),
    [
        ("Horn in F", Instrument.HORN),
        ("B♭ Clarinet", Instrument.CLARINET),
        ("Clarinet in B♭", Instrument.CLARINET),
        ("Horn in F#", Instrument.HORN),
        ("Trumpet in Bb", Instrument.TRUMPET),
        ("Alto Saxophone", Instrument.SAXOPHONE),
        ("Bariton", PerformerKind.VOICE),
        ("Zink", PerformerKind.UNKNOWN),
    ],
)
def test_a_part_name_names_its_performer(
    part_name: str, performer: Instrument | PerformerKind
) -> None:
    expectation = survey_expectation_from_answer_key(
        _answer_key(header="", part_names=(part_name,))
    )

    assert expectation.performers == (performer,)

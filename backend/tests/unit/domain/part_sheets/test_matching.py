from dataclasses import replace

import pytest

from app.domain.part_sheets.matching import (
    main_part_of_sheet,
    suggested_part_of_sheet,
)
from app.domain.score.basics.instrument import (
    Instrument,
)
from tests.support.sample_part_scores import PartNotes, score_of_parts

FULL_SCORE = score_of_parts(
    PartNotes(part_id="P1", name="Soprano", measures=("CDEF", "GABC")),
    PartNotes(part_id="P2", name="Alto", measures=("AAGG", "FFEE")),
)


def suggestion_for(*, steps: tuple[str, ...], name: str, file_name: str) -> str | None:
    sheet = score_of_parts(PartNotes(part_id="P1", name=name, measures=steps))
    return suggested_part_of_sheet(score=FULL_SCORE, sheet_score=sheet, upload_file_name=file_name)


def test_the_part_with_the_same_notes_is_suggested() -> None:
    suggestion = suggestion_for(steps=("AAGG", "FFEE"), name="Part 1", file_name="scan.pdf")

    assert suggestion == "P2"


def test_a_few_misread_notes_do_not_change_the_suggestion() -> None:
    suggestion = suggestion_for(steps=("CDEF", "GABD"), name="Part 1", file_name="scan.pdf")

    assert suggestion == "P1"


def test_the_file_name_decides_between_parts_with_the_same_notes() -> None:
    unison_score = score_of_parts(
        PartNotes(part_id="P1", name="Soprano", measures=("CDEF",)),
        PartNotes(part_id="P2", name="Alto", measures=("CDEF",)),
    )
    sheet = score_of_parts(PartNotes(part_id="P1", name="Part 1", measures=("CDEF",)))

    by_file_name = suggested_part_of_sheet(
        score=unison_score, sheet_score=sheet, upload_file_name="alto.pdf"
    )
    by_notes_alone = suggested_part_of_sheet(
        score=unison_score, sheet_score=sheet, upload_file_name="scan.pdf"
    )

    assert by_file_name == "P2"
    assert by_notes_alone is None


def test_nothing_is_suggested_for_other_music() -> None:
    suggestion = suggestion_for(steps=("BBBB",), name="Part 1", file_name="scan.pdf")

    assert suggestion is None


def test_a_sheet_without_notes_is_not_matched_to_a_part_without_notes() -> None:
    score = score_of_parts(PartNotes(part_id="P1", name="Soprano", measures=("",)))
    sheet = score_of_parts(PartNotes(part_id="P1", name="Part 1", measures=("",)))

    assert suggested_part_of_sheet(score=score, sheet_score=sheet, upload_file_name="x.pdf") is None


@pytest.mark.parametrize(
    ("file_name", "expected"),
    [
        ("alto.pdf", "P2"),
        ("alto_2.pdf", "P2"),
        ("alto flute.pdf", None),
        ("Cello.pdf", "P3"),
        ("soprano 2.pdf", "P4"),
        ("Part 1.pdf", None),
    ],
)
def test_names_decide_between_parts_with_the_same_notes(
    file_name: str, expected: str | None
) -> None:
    score = score_of_parts(
        PartNotes(part_id="P1", name="Part 1", measures=("CDEF",)),
        PartNotes(part_id="P2", name="Alto", measures=("CDEF",)),
        PartNotes(part_id="P3", name="Violoncello", measures=("CDEF",)),
        PartNotes(part_id="P4", name="Soprano 2", measures=("CDEF",)),
    )
    cello = replace(score.parts[2], instrument=Instrument.CELLO)
    score = replace(score, parts=(*score.parts[:2], cello, score.parts[3]))
    sheet = score_of_parts(PartNotes(part_id="P1", name="Part 1", measures=("CDEF",)))

    suggestion = suggested_part_of_sheet(score=score, sheet_score=sheet, upload_file_name=file_name)

    assert suggestion == expected


def test_the_part_with_the_most_notes_stands_for_the_sheet() -> None:
    sheet = score_of_parts(
        PartNotes(part_id="P1", name="Cue", measures=("C",)),
        PartNotes(part_id="P2", name="Alto", measures=("CDEF",)),
    )

    assert main_part_of_sheet(sheet).element_id == "P2"

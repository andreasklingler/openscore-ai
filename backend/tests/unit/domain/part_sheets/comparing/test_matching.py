from app.domain.part_sheets.comparing.matching import suggested_part_of_sheet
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

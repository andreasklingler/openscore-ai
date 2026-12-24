from pathlib import Path

from app.evaluation.answers.evaluation_set import (
    EvaluationSheet,
    find_evaluation_sheets,
)


def test_every_folder_but_results_and_hidden_ones_is_a_sheet_sorted_by_name(tmp_path: Path) -> None:
    for folder_name in ("waltz", "results", ".git", "anthem"):
        (tmp_path / folder_name).mkdir()
    (tmp_path / "notes.txt").write_text("not a sheet")

    sheets = find_evaluation_sheets(tmp_path)

    assert sheets == (
        EvaluationSheet(name="anthem", folder=tmp_path / "anthem"),
        EvaluationSheet(name="waltz", folder=tmp_path / "waltz"),
    )


def test_a_sheet_names_its_scan_and_answer_key(tmp_path: Path) -> None:
    sheet = EvaluationSheet(name="waltz", folder=tmp_path / "waltz")

    assert sheet.sheet_path == tmp_path / "waltz" / "sheet.pdf"
    assert sheet.answer_key_path == tmp_path / "waltz" / "answer.musicxml"


def test_a_sheet_names_its_part_sheets_in_name_order(tmp_path: Path) -> None:
    sheet = EvaluationSheet(name="choir", folder=tmp_path)
    assert sheet.part_sheet_paths == ()

    (tmp_path / "parts").mkdir()
    for file_name in ("tenor.pdf", "alto.pdf", "notes.txt"):
        (tmp_path / "parts" / file_name).write_bytes(b"")

    assert [path.name for path in sheet.part_sheet_paths] == ["alto.pdf", "tenor.pdf"]

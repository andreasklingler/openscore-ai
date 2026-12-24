"""The evaluation set on disk: one folder per sheet, plus the folder the reports go to.

```
evaluation/
├── <sheet-name>/
│   ├── sheet.pdf          the scan, as a user would upload it
│   ├── answer.musicxml    the correct transcription, made by hand in MuseScore
│   └── parts/*.pdf        optional part sheets, named after their part, e.g. `alto.pdf`
└── results/               written by the evaluation run
```
"""

from dataclasses import dataclass
from pathlib import Path

SHEET_FILE_NAME = "sheet.pdf"
ANSWER_KEY_FILE_NAME = "answer.musicxml"
RESULTS_FOLDER_NAME = "results"
PART_SHEETS_FOLDER_NAME = "parts"
HIDDEN_NAME_PREFIX = "."


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationSheet:
    """One sheet of the evaluation set.

    Attributes:
        name: The sheet's folder name; the only thing about a sheet that logs and reports name.
        folder: The sheet's folder, holding `sheet.pdf` and `answer.musicxml`.
    """

    name: str
    folder: Path

    @property
    def sheet_path(self) -> Path:
        """The scan, as a user would upload it."""
        return self.folder / SHEET_FILE_NAME

    @property
    def answer_key_path(self) -> Path:
        """The correct transcription."""
        return self.folder / ANSWER_KEY_FILE_NAME

    @property
    def part_sheet_paths(self) -> tuple[Path, ...]:
        """The sheet's part sheets in name order; empty without a `parts` folder."""
        paths = (self.folder / PART_SHEETS_FOLDER_NAME).glob("*")
        return tuple(sorted(path for path in paths if path.suffix.lower() == ".pdf"))


def find_evaluation_sheets(evaluation_directory: Path) -> tuple[EvaluationSheet, ...]:
    """List every sheet folder of the evaluation set, sorted by name.

    Every folder except `results` counts as a sheet; files next to the folders and hidden
    folders (names starting with `.`, e.g. `.git`) are ignored.
    A folder that lacks one of its two files is still listed, so the run reports it as skipped
    instead of quietly leaving it out.
    """
    sheet_folders = [
        path
        for path in evaluation_directory.iterdir()
        if path.is_dir() and path.name != RESULTS_FOLDER_NAME and not _is_hidden(path)
    ]
    sorted_folders = sorted(sheet_folders, key=lambda folder: folder.name)
    return tuple(EvaluationSheet(name=folder.name, folder=folder) for folder in sorted_folders)


def _is_hidden(path: Path) -> bool:
    """Whether the folder is hidden, by the Unix convention of a leading dot."""
    return path.name.startswith(HIDDEN_NAME_PREFIX)

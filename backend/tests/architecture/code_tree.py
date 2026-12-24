"""Reads the folders and modules of `app`, for the structure checks."""

import ast
from pathlib import Path

BACKEND_DIRECTORY = Path(__file__).parents[2]
APP_DIRECTORY = BACKEND_DIRECTORY / "app"
# Alembic decides the layout of the migrations, and they are never imported by name.
GENERATED_FOLDERS = frozenset({"migrations", "__pycache__"})


def is_checked(path: Path) -> bool:
    """Whether the structure rules apply to a file or folder of `app`."""
    return GENERATED_FOLDERS.isdisjoint(path.relative_to(APP_DIRECTORY).parts)


def source_files() -> list[Path]:
    """Every Python file of `app`."""
    return sorted(path for path in APP_DIRECTORY.rglob("*.py") if is_checked(path))


def modules_of(folder: Path) -> list[Path]:
    """The modules directly in a folder, without its `__init__.py`."""
    return sorted(path for path in folder.glob("*.py") if path.name != "__init__.py")


def subfolders_of(folder: Path) -> list[Path]:
    """The folders with Python code directly in a folder."""
    return sorted(
        path
        for path in folder.iterdir()
        if path.is_dir() and is_checked(path) and any(path.rglob("*.py"))
    )


def folders() -> list[Path]:
    """`app` and every folder below it that holds Python code."""
    below = (path for path in APP_DIRECTORY.rglob("*") if path.is_dir() and is_checked(path))
    return [APP_DIRECTORY, *sorted(path for path in below if any(path.rglob("*.py")))]


def folder_name(folder: Path) -> str:
    """Name a folder as the rules do, such as `app/domain/score`."""
    return folder.relative_to(BACKEND_DIRECTORY).as_posix()


def holds_only_a_docstring(source_file: Path) -> bool:
    """Whether a file has no code: nothing but, at most, its docstring."""
    statements = ast.parse(source_file.read_text(encoding="utf-8")).body
    return all(
        isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)
        for statement in statements
    )

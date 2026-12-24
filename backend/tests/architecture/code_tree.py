"""Reads the folders, modules and imports of `app`, for the structure checks."""

import ast
from collections.abc import Iterator
from functools import cache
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


def has_relative_import(source_file: Path) -> bool:
    """Whether a file imports by a relative name, also inside functions."""
    return any(
        isinstance(node, ast.ImportFrom) and node.level > 0
        for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8")))
    )


def holds_only_a_docstring(source_file: Path) -> bool:
    """Whether a file has no code: nothing but, at most, its docstring."""
    statements = ast.parse(source_file.read_text(encoding="utf-8")).body
    return all(
        isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)
        for statement in statements
    )


@cache
def imported_names(source_file: Path) -> tuple[str, ...]:
    """The dotted name of everything from `app` a file imports, also inside functions."""
    return tuple(name for name in _all_imported_names(source_file) if name.startswith("app."))


def _all_imported_names(source_file: Path) -> Iterator[str]:
    for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8"))):
        match node:
            case ast.ImportFrom(module=str(module), names=names):
                yield from (f"{module}.{alias.name}" for alias in names)
            case ast.Import(names=names):
                yield from (alias.name for alias in names)
            case _:
                pass


def child_of(*, folder: Path, imported_name: str) -> str | None:
    """The subfolder or module of `folder` that an imported name lies in, if it lies in it."""
    folder_parts = folder.relative_to(BACKEND_DIRECTORY).parts
    name_parts = tuple(imported_name.split("."))
    if name_parts[: len(folder_parts)] != folder_parts or len(name_parts) <= len(folder_parts):
        return None
    return name_parts[len(folder_parts)]


def used_siblings(*, folder: Path, child: Path) -> frozenset[str]:
    """Name the other children of `folder` that the code of one child imports."""
    files = sorted(child.rglob("*.py")) if child.is_dir() else [child]
    used = {
        child_of(folder=folder, imported_name=name)
        for source_file in files
        for name in imported_names(source_file)
    }
    return frozenset(name for name in used if name is not None and name != child.stem)

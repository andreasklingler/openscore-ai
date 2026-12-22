"""Each folder of `app` imports only the folders listed for it, so the layering stays as it is.

A new dependency between folders is a design decision: add it to the table here in the same
change, and say why in the pull request.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

APP_DIRECTORY = Path(__file__).parents[2] / "app"

ALLOWED_IMPORTS: dict[str, frozenset[str]] = {
    "__init__": frozenset(),
    # The core of the app: settings, and the data types with the music rules.
    "core": frozenset(),
    "domain": frozenset(),
    # Technical parts, built on the core.
    "exporters": frozenset({"core", "domain"}),
    "imaging": frozenset({"domain"}),
    "llm": frozenset({"core", "domain"}),
    "storage": frozenset({"core", "domain"}),
    # The steps of the app, and what calls them.
    "services": frozenset({"core", "domain", "exporters", "imaging", "llm", "storage"}),
    "api": frozenset({"core", "domain", "services"}),
    "evaluation": frozenset({"core", "domain", "llm", "services", "storage"}),
    # Entry points, which wire the app together.
    "main": frozenset({"api", "core", "exporters", "services", "storage"}),
    "openapi_schema_export": frozenset({"core", "main"}),
    "worker_main": frozenset({"core", "llm", "services", "storage"}),
}


def _folder_names() -> list[str]:
    """Name every folder of `app`, and every module directly in it."""
    folders = [
        path.name for path in APP_DIRECTORY.iterdir() if path.is_dir() and any(path.rglob("*.py"))
    ]
    modules = [path.stem for path in APP_DIRECTORY.glob("*.py")]
    return sorted([*folders, *modules])


def _source_files(folder_name: str) -> list[Path]:
    folder = APP_DIRECTORY / folder_name
    if folder.is_dir():
        return sorted(folder.rglob("*.py"))
    return [folder.with_suffix(".py")]


def _imported_module_names(source_file: Path) -> Iterator[str]:
    """Yield the absolute name of everything the file imports, also inside functions."""
    for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8"))):
        match node:
            case ast.ImportFrom(module=str(module), names=names):
                yield from (f"{module}.{alias.name}" for alias in names)
            case ast.Import(names=names):
                yield from (alias.name for alias in names)
            case _:
                pass


def _has_relative_import(source_file: Path) -> bool:
    return any(
        isinstance(node, ast.ImportFrom) and node.level > 0
        for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8")))
    )


def _imported_folders(folder_name: str) -> set[str]:
    imported_names = (
        name.split(".")
        for source_file in _source_files(folder_name)
        for name in _imported_module_names(source_file)
    )
    return {parts[1] for parts in imported_names if parts[0] == "app"} - {folder_name}


def test_every_folder_of_the_app_has_its_allowed_imports_listed() -> None:
    assert _folder_names() == sorted(ALLOWED_IMPORTS)


@pytest.mark.parametrize("folder_name", sorted(ALLOWED_IMPORTS))
def test_a_folder_imports_exactly_the_folders_listed_for_it(folder_name: str) -> None:
    assert _imported_folders(folder_name) == ALLOWED_IMPORTS[folder_name]


def test_the_app_has_no_relative_imports() -> None:
    """A relative import would name another folder without `app.`, unseen by the check above."""
    files_with_relative_imports = [
        source_file.relative_to(APP_DIRECTORY)
        for source_file in sorted(APP_DIRECTORY.rglob("*.py"))
        if _has_relative_import(source_file)
    ]

    assert files_with_relative_imports == []

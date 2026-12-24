"""The structure rules of `app` and its tests, see docs/conventions.md, section 2."""

import tomllib

import pytest

from tests.architecture.code_tree import (
    APP_DIRECTORY,
    BACKEND_DIRECTORY,
    folder_name,
    folders,
    holds_only_a_docstring,
    modules_of,
    source_files,
    subfolders_of,
)

MOST_MODULES_PER_FOLDER = 10
TESTS_DIRECTORY = BACKEND_DIRECTORY / "tests"
FOLDERS_WITH_SUBFOLDERS = [folder for folder in folders() if subfolders_of(folder)]


def _folders_with_a_layers_contract() -> list[str]:
    """The folders whose layers `lint-imports` checks, named as `folder_name` does."""
    settings = tomllib.loads((BACKEND_DIRECTORY / "pyproject.toml").read_text(encoding="utf-8"))
    return [
        container.replace(".", "/")
        for contract in settings["tool"]["importlinter"]["contracts"]
        if contract["type"] == "layers" and contract["exhaustive"]
        for container in contract["containers"]
    ]


def test_every_folder_with_subfolders_has_a_layers_contract() -> None:
    names = [folder_name(folder) for folder in FOLDERS_WITH_SUBFOLDERS]

    assert sorted(_folders_with_a_layers_contract()) == sorted(names)


def test_a_folder_holds_modules_or_subfolders_but_not_both() -> None:
    mixed_folders = [
        folder_name(folder)
        for folder in FOLDERS_WITH_SUBFOLDERS
        if modules_of(folder) and folder != APP_DIRECTORY
    ]

    assert mixed_folders == []


def test_a_folder_holds_at_most_ten_modules() -> None:
    crowded_folders = {
        folder_name(folder): len(modules_of(folder))
        for folder in folders()
        if len(modules_of(folder)) > MOST_MODULES_PER_FOLDER
    }

    assert crowded_folders == {}


@pytest.mark.parametrize("kind", ["unit", "integration"])
def test_every_test_folder_matches_a_folder_of_the_app(kind: str) -> None:
    root = TESTS_DIRECTORY / kind
    unmatched_folders = [
        test_file.parent.relative_to(root).as_posix()
        for test_file in sorted(root.rglob("test_*.py"))
        if not (APP_DIRECTORY / test_file.parent.relative_to(root)).is_dir()
    ]

    assert unmatched_folders == []


def test_the_package_files_hold_no_code() -> None:
    """Code in an `__init__.py` would escape the mixing and size rules."""
    package_files_with_code = [
        source_file.relative_to(APP_DIRECTORY)
        for source_file in source_files()
        if source_file.name == "__init__.py" and not holds_only_a_docstring(source_file)
    ]

    assert package_files_with_code == []

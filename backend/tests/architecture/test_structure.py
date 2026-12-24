"""The structure rules of `app` and its tests, see docs/conventions.md, section 2."""

from graphlib import TopologicalSorter
from pathlib import Path

import pytest

from tests.architecture.code_tree import (
    APP_DIRECTORY,
    BACKEND_DIRECTORY,
    folder_name,
    folders,
    has_relative_import,
    holds_only_a_docstring,
    modules_of,
    source_files,
    subfolders_of,
    used_siblings,
)
from tests.architecture.dependency_rules import ALLOWED_DEPENDENCIES

MOST_MODULES_PER_FOLDER = 10
TESTS_DIRECTORY = BACKEND_DIRECTORY / "tests"
FOLDERS_WITH_SUBFOLDERS = [folder for folder in folders() if subfolders_of(folder)]


def _children_with_rules(folder: Path) -> list[Path]:
    """The subfolders of a folder, and for `app` its entry point modules too."""
    entry_points = modules_of(folder) if folder == APP_DIRECTORY else []
    return [*subfolders_of(folder), *entry_points]


def test_every_folder_with_subfolders_has_dependency_rules() -> None:
    names = [folder_name(folder) for folder in FOLDERS_WITH_SUBFOLDERS]

    assert sorted(names) == sorted(ALLOWED_DEPENDENCIES)


@pytest.mark.parametrize("folder", FOLDERS_WITH_SUBFOLDERS, ids=folder_name)
def test_the_children_of_a_folder_use_exactly_the_siblings_listed_for_them(folder: Path) -> None:
    used = {
        child.stem: used_siblings(folder=folder, child=child)
        for child in _children_with_rules(folder)
    }

    assert used == ALLOWED_DEPENDENCIES[folder_name(folder)]


@pytest.mark.parametrize("name", sorted(ALLOWED_DEPENDENCIES))
def test_the_dependencies_of_a_folder_form_no_circle(name: str) -> None:
    # `static_order` raises `CycleError`, naming the circle, when there is one.
    ordered = tuple(TopologicalSorter(ALLOWED_DEPENDENCIES[name]).static_order())

    assert set(ordered) == set(ALLOWED_DEPENDENCIES[name])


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


def test_the_app_has_no_relative_imports() -> None:
    """A relative import would name another folder without `app.`, unseen by the checks above."""
    files_with_relative_imports = [
        source_file.relative_to(APP_DIRECTORY)
        for source_file in source_files()
        if has_relative_import(source_file)
    ]

    assert files_with_relative_imports == []


def test_the_package_files_hold_no_code() -> None:
    """Code in an `__init__.py` would escape the dependency, mixing and size rules."""
    package_files_with_code = [
        source_file.relative_to(APP_DIRECTORY)
        for source_file in source_files()
        if source_file.name == "__init__.py" and not holds_only_a_docstring(source_file)
    ]

    assert package_files_with_code == []

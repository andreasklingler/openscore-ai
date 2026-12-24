"""The structure rules of `app`, see docs/conventions.md, section 2."""

import tomllib

from tests.architecture.code_tree import (
    APP_DIRECTORY,
    BACKEND_DIRECTORY,
    folder_name,
    folders,
    modules_of,
    subfolders_of,
)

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

"""The code wiki (docs/wiki) must only point at code that exists."""

import re
from dataclasses import dataclass
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
WIKI_DIRECTORY = REPOSITORY_ROOT / "docs" / "wiki"
APP_DIRECTORY = REPOSITORY_ROOT / "backend" / "app"

MARKDOWN_LINK = re.compile(r"\[(?P<text>[^\]]+)\]\((?P<target>[^)\s]+)\)")
# A link text that names one symbol, such as `JobWorker` or `JobWorker.run_next_work`.
SYMBOL_TEXT = re.compile(r"`(?P<name>[A-Za-z_][\w.]*)`")
CODE_SUFFIXES = frozenset({".py", ".ts", ".tsx"})


@dataclass(frozen=True, slots=True, kw_only=True)
class WikiLink:
    """A relative link on a wiki page."""

    page_name: str
    text: str
    target_path: Path


def relative_wiki_links() -> list[WikiLink]:
    """Every link of every wiki page that points into the repository."""
    links: list[WikiLink] = []
    for page in sorted(WIKI_DIRECTORY.glob("*.md")):
        for match in MARKDOWN_LINK.finditer(page.read_text(encoding="utf-8")):
            target = match["target"].split("#")[0]
            if target == "" or "://" in target:
                continue
            target_path = (page.parent / target).resolve()
            links.append(WikiLink(page_name=page.name, text=match["text"], target_path=target_path))
    return links


def is_defined_in(*, symbol_name: str, source: str) -> bool:
    """Whether Python or TypeScript source defines every part of a name such as `Class.method`.

    The parts are looked for in the file as a whole, not nested in each other.
    """
    return all(
        re.search(
            pattern=rf"\b(def|class|function|const|type)\s+{re.escape(name_part)}\b",
            string=source,
        )
        is not None
        for name_part in symbol_name.split(".")
    )


def missing_linked_symbols() -> list[str]:
    """Every linked symbol that the linked code file does not define."""
    missing_symbols: list[str] = []
    for link in relative_wiki_links():
        symbol_match = SYMBOL_TEXT.fullmatch(link.text)
        if symbol_match is None or link.target_path.suffix not in CODE_SUFFIXES:
            continue
        source = link.target_path.read_text(encoding="utf-8")
        if not is_defined_in(symbol_name=symbol_match["name"], source=source):
            missing_symbols.append(f"{link.page_name}: {link.text} in {link.target_path.name}")
    return missing_symbols


def test_every_wiki_link_points_at_an_existing_file() -> None:
    broken_links = [
        f"{link.page_name}: {link.target_path}"
        for link in relative_wiki_links()
        if not link.target_path.exists()
    ]

    assert broken_links == []


def test_every_linked_symbol_is_defined_in_the_linked_file() -> None:
    assert missing_linked_symbols() == []


def test_the_module_index_lists_every_backend_module() -> None:
    linked_paths = {
        link.target_path for link in relative_wiki_links() if link.page_name == "modules.md"
    }
    unlisted_modules = [
        module.relative_to(APP_DIRECTORY).as_posix()
        for module in sorted(APP_DIRECTORY.rglob("*.py"))
        if module.name != "__init__.py"
        and "migrations" not in module.parts
        and module not in linked_paths
    ]

    assert unlisted_modules == []

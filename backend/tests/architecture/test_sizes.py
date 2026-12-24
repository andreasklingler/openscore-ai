"""The size limits of modules and functions, see docs/conventions.md, section 2."""

import ast
from collections.abc import Iterator
from pathlib import Path

from tests.architecture.code_tree import BACKEND_DIRECTORY, source_files
from tests.architecture.size_exceptions import LONG_FUNCTIONS, LONG_MODULES

MOST_LINES_PER_MODULE = 400
MOST_LINES_PER_FUNCTION = 40


def _module_name(source_file: Path) -> str:
    return source_file.relative_to(BACKEND_DIRECTORY).as_posix()


def _body_line_count(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Count the lines of a function's code, without its signature and docstring."""
    statements = function.body[1:] if ast.get_docstring(function) is not None else function.body
    if not statements or function.end_lineno is None:
        return 0
    return function.end_lineno - statements[0].lineno + 1


def _functions_by_qualified_name(
    *, node: ast.AST, scope: str = ""
) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Yield every function with its classes and outer functions, such as `JobWorker.__init__`.

    A bare name would let an exception for one function also excuse a namesake in the file.
    """
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            yield from _functions_by_qualified_name(node=child, scope=f"{scope}{child.name}.")
        elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            yield f"{scope}{child.name}", child
            yield from _functions_by_qualified_name(node=child, scope=f"{scope}{child.name}.")
        else:
            yield from _functions_by_qualified_name(node=child, scope=scope)


def _long_functions(source_file: Path) -> set[str]:
    tree = ast.parse(source_file.read_text(encoding="utf-8"))
    return {
        f"{_module_name(source_file)}::{name}"
        for name, function in _functions_by_qualified_name(node=tree)
        if _body_line_count(function) > MOST_LINES_PER_FUNCTION
    }


def test_no_module_is_longer_than_the_limit() -> None:
    long_modules = {
        _module_name(source_file)
        for source_file in source_files()
        if len(source_file.read_text(encoding="utf-8").splitlines()) > MOST_LINES_PER_MODULE
    }

    # Equality also fails for an exception that is no longer needed.
    assert long_modules == LONG_MODULES


def test_no_function_is_longer_than_the_limit() -> None:
    long_functions = set[str]().union(*(_long_functions(file) for file in source_files()))

    assert long_functions == LONG_FUNCTIONS

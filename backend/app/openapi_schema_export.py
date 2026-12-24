"""Write the API's OpenAPI schema to a file: `python -m app.openapi_schema_export <path>`.

The frontend generates its API types from this file (`frontend/openapi.json`), so frontend and
backend can't drift. A test fails when the committed file differs from the schema of the app.
"""

import json
import sys
from pathlib import Path

from app.core.config import (
    AppSettings,
)
from app.main import (
    create_app,
)

JSON_INDENT = 2
EXPECTED_ARGUMENT_COUNT = 1


def openapi_schema_as_json_text() -> str:
    """Return the OpenAPI schema of the app as stable, indented JSON text with a final newline.

    The schema does not depend on settings, so the defaults are used; building the app opens
    no database connection and writes no files.
    """
    application = create_app(settings=AppSettings())
    schema = application.openapi()
    json_text = json.dumps(schema, indent=JSON_INDENT, sort_keys=True, ensure_ascii=False)
    return json_text + "\n"


def write_openapi_schema(*, schema_path: Path) -> None:
    """Write the OpenAPI schema of the app to `schema_path`."""
    schema_text = openapi_schema_as_json_text()
    schema_path.write_text(schema_text, encoding="utf-8")


def main() -> None:
    """Write the schema to the path given as the only command line argument."""
    arguments = sys.argv[1:]
    if len(arguments) != EXPECTED_ARGUMENT_COUNT:
        sys.exit("Usage: python -m app.openapi_schema_export <path to openapi.json>")
    schema_path = Path(arguments[0])
    write_openapi_schema(schema_path=schema_path)


if __name__ == "__main__":
    main()

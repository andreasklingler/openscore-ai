from pathlib import Path

import pytest

from app.openapi_schema_export import main, openapi_schema_as_json_text

COMMITTED_SCHEMA_PATH = Path(__file__).parents[3] / "frontend" / "openapi.json"
REGENERATE_COMMAND = "cd backend && python -m app.openapi_schema_export ../frontend/openapi.json"


def test_committed_frontend_schema_matches_the_app() -> None:
    committed_schema_text = COMMITTED_SCHEMA_PATH.read_text(encoding="utf-8")

    current_schema_text = openapi_schema_as_json_text()

    assert committed_schema_text == current_schema_text, f"Regenerate it: {REGENERATE_COMMAND}"


def test_main_writes_to_the_path_given_as_argument(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    schema_path = tmp_path / "openapi.json"
    monkeypatch.setattr("sys.argv", ["openapi_schema_export", str(schema_path)])

    main()

    assert schema_path.read_text(encoding="utf-8") == openapi_schema_as_json_text()

"""Check a JSON schema against the rules of OpenAI's strict structured output."""

from pydantic import JsonValue


def strict_mode_problems(*, schema: JsonValue, path: str = "$") -> list[str]:
    """Walk a JSON schema and list what OpenAI's strict structured output would reject."""
    problems: list[str] = []
    if isinstance(schema, list):
        for index, item in enumerate(schema):
            problems += strict_mode_problems(schema=item, path=f"{path}[{index}]")
        return problems
    if not isinstance(schema, dict):
        return problems
    for unsupported_keyword in ("oneOf", "allOf", "discriminator", "default"):
        if unsupported_keyword in schema:
            problems.append(f"{path}: {unsupported_keyword}")
    if "$ref" in schema and len(schema) > 1:
        problems.append(f"{path}: keywords next to $ref")
    pattern = schema.get("pattern")
    if isinstance(pattern, str) and "(?P<" in pattern:
        problems.append(f"{path}: pattern with a Python named group")
    properties = schema.get("properties")
    if isinstance(properties, dict):
        if schema.get("additionalProperties") is not False:
            problems.append(f"{path}: additionalProperties is not false")
        required = schema.get("required")
        if not isinstance(required, list) or set(required) != set(properties):
            problems.append(f"{path}: not every property is required")
    for key, value in schema.items():
        problems += strict_mode_problems(schema=value, path=f"{path}.{key}")
    return problems

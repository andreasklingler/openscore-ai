"""What the output schemas of all AI stages share: the base model and how blank text is read.

The output schemas of every stage are sent to OpenAI's strict structured output, so they follow
its rules: every object forbids extra properties, every field is required (optional values are
nullable instead of having a default), and unions are plain `anyOf` with a kind field.

A change to the base model changes the JSON schema of every stage, and each of those needs a new
version.
"""

from pydantic import BaseModel, ConfigDict


class OutputModel(BaseModel):
    """Base of all output models: immutable and strict about unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)


def printed_text_or_none(text: str | None) -> str | None:
    """Strip surrounding spaces; treat text with nothing else as not printed."""
    if text is None:
        return None
    stripped_text = text.strip()
    if stripped_text == "":
        return None
    return stripped_text

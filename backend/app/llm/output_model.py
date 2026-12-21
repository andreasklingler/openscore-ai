"""What the output schemas of all AI stages share: the base model and common fields.

The output schemas of every stage are sent to OpenAI's strict structured output, so they follow
its rules: every object forbids extra properties, every field is required (optional values are
nullable instead of having a default), and unions are plain `anyOf` with a kind field.

Field descriptions end up in the JSON schemas the models read. A change to anything here
therefore changes every schema that uses it, and each of those needs a new version.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Confidence = Annotated[float, Field(ge=0, le=1, description="How sure you are, 0 to 1.")]

PrintedText = Annotated[
    str | None, Field(description="The text as printed on this page, or null if not printed.")
]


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

"""What the AI calls of a job used, per model, and what that costs.

See "Reading cost" in docs/spec/modules/jobs-and-storage.md.
"""

from dataclasses import dataclass

from app.domain.shared.validation import (
    require_at_least,
    require_not_empty,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelTokenUsage:
    """Tokens of one model: of one attempt, or summed over all attempts of a job.

    Attributes:
        model: The model name sent to the provider.
        input_tokens: Tokens sent to the model.
        output_tokens: Tokens the model wrote, reasoning tokens included.
    """

    model: str
    input_tokens: int
    output_tokens: int

    def __post_init__(self) -> None:
        """Reject an empty model name and negative token counts."""
        require_not_empty(field_name="model", values=self.model)
        require_at_least(field_name="input_tokens", value=self.input_tokens, minimum=0)
        require_at_least(field_name="output_tokens", value=self.output_tokens, minimum=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class JobAiUsage:
    """What all AI calls of a job used and cost. Stored results add nothing.

    Attributes:
        input_tokens: Input tokens over all models.
        output_tokens: Output tokens over all models.
        cost_usd: The cost in US dollars; None when a used model has no price, because a sum
            over only some models would look cheaper than the job was.
    """

    input_tokens: int
    output_tokens: int
    cost_usd: float | None

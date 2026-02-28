"""Filter result model for context filtering pipeline."""

from pydantic import BaseModel


class FilterResult(BaseModel):
    """Result of context filter evaluation."""
    passed: bool
    reasons: list[str] = []

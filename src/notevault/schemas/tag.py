"""Tag Pydantic schemas."""
from __future__ import annotations

from pydantic import BaseModel, Field


class TagCreate(BaseModel):
    """Create or rename tag payload."""

    name: str = Field(min_length=1, max_length=50)


class TagOut(BaseModel):
    """Tag with usage count."""

    id: int
    name: str
    note_count: int = 0


class TagSuggestion(BaseModel):
    """Suggested tag with confidence."""

    name: str
    confidence: float

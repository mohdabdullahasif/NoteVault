"""Note Pydantic schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class NoteCreate(BaseModel):
    """Create note payload."""

    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=20000)
    pinned: bool = False
    archived: bool = False
    tags: list[str] = Field(default_factory=list)


class NoteUpdate(BaseModel):
    """Full or partial note update payload."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, max_length=20000)
    pinned: bool | None = None
    archived: bool | None = None
    tags: list[str] | None = None


class NoteOut(BaseModel):
    """Note response model."""

    id: int
    title: str
    content: str
    pinned: bool
    archived: bool
    deleted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    tags: list[str] = Field(default_factory=list)


class NoteListResponse(BaseModel):
    """Paginated note list."""

    total: int
    limit: int
    offset: int
    items: list[NoteOut]


class SemanticSearchResult(BaseModel):
    """Note ranked by semantic/hybrid similarity."""

    note: NoteOut
    score: float

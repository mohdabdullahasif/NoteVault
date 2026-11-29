"""Tag management service."""
from __future__ import annotations

from fastapi import status
from sqlalchemy.orm import Session

from notevault.errors import AppError
from notevault.models.tag import Tag
from notevault.repositories.tags import TagRepository
from notevault.schemas.tag import TagOut


class TagService:
    """Business logic for user-scoped tags."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.tags = TagRepository(db)

    def list_tags(self, user_id: int) -> list[TagOut]:
        return [
            TagOut(id=tag.id, name=tag.name, note_count=count)
            for tag, count in self.tags.list_with_counts(user_id)
        ]

    def create_tag(self, user_id: int, name: str) -> TagOut:
        cleaned = name.strip()
        if not cleaned:
            raise AppError("invalid_tag", "Tag name cannot be empty", status.HTTP_422_UNPROCESSABLE_ENTITY)
        existing = self.tags.get_by_name(user_id, cleaned)
        if existing is not None:
            raise AppError("tag_exists", "Tag already exists", status.HTTP_409_CONFLICT)
        tag = Tag(user_id=user_id, name=cleaned, name_lower=cleaned.lower())
        self.db.add(tag)
        self.db.flush()
        self.db.refresh(tag)
        return TagOut(id=tag.id, name=tag.name, note_count=0)

    def rename_tag(self, user_id: int, tag_id: int, name: str) -> TagOut:
        tag = self.tags.get_by_id(user_id, tag_id)
        if tag is None:
            raise AppError("tag_not_found", "Tag not found", status.HTTP_404_NOT_FOUND)
        cleaned = name.strip()
        other = self.tags.get_by_name(user_id, cleaned)
        if other is not None and other.id != tag.id:
            raise AppError("tag_exists", "Tag name already in use", status.HTTP_409_CONFLICT)
        tag.name = cleaned
        tag.name_lower = cleaned.lower()
        self.db.flush()
        return TagOut(id=tag.id, name=tag.name, note_count=0)

    def delete_tag(self, user_id: int, tag_id: int) -> None:
        tag = self.tags.get_by_id(user_id, tag_id)
        if tag is None:
            raise AppError("tag_not_found", "Tag not found", status.HTTP_404_NOT_FOUND)
        self.tags.delete(tag)

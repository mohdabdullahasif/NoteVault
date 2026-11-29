"""Tag repository."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from notevault.models.tag import NoteTag, Tag


class TagRepository:
    """Data access for user-scoped tags."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: int, tag_id: int) -> Tag | None:
        return self.db.scalar(
            select(Tag).where(Tag.id == tag_id, Tag.user_id == user_id)
        )

    def get_by_name(self, user_id: int, name: str) -> Tag | None:
        return self.db.scalar(
            select(Tag).where(Tag.user_id == user_id, Tag.name_lower == name.strip().lower())
        )

    def get_or_create_many(self, user_id: int, names: list[str]) -> list[Tag]:
        tags: list[Tag] = []
        seen: set[str] = set()
        for raw in names:
            cleaned = raw.strip()
            lower = cleaned.lower()
            if not cleaned or lower in seen:
                continue
            seen.add(lower)
            tag = self.get_by_name(user_id, cleaned)
            if tag is None:
                tag = Tag(user_id=user_id, name=cleaned, name_lower=lower)
                self.db.add(tag)
                self.db.flush()
            tags.append(tag)
        return tags

    def list_with_counts(self, user_id: int) -> list[tuple[Tag, int]]:
        rows = self.db.execute(
            select(Tag, func.count(NoteTag.note_id))
            .outerjoin(NoteTag, Tag.id == NoteTag.tag_id)
            .where(Tag.user_id == user_id)
            .group_by(Tag.id)
            .order_by(Tag.name_lower)
        ).all()
        return [(row[0], int(row[1])) for row in rows]

    def delete(self, tag: Tag) -> None:
        self.db.delete(tag)
        self.db.flush()

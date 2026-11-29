"""Note repository with eager-loaded tags and flexible filtering."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session, selectinload

from notevault.models.note import Note
from notevault.models.tag import NoteTag, Tag


class NoteRepository:
    """Data access for user-owned notes."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: int, note_id: int, include_deleted: bool = False) -> Note | None:
        stmt = (
            select(Note)
            .options(selectinload(Note.tags))
            .where(Note.id == note_id, Note.user_id == user_id)
        )
        if not include_deleted:
            stmt = stmt.where(Note.deleted_at.is_(None))
        return self.db.scalar(stmt)

    def list_notes(
        self,
        user_id: int,
        tags: list[str] | None = None,
        match: str = "any",
        pinned: bool | None = None,
        archived: bool | None = None,
        q: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Note], int]:
        stmt = select(Note).options(selectinload(Note.tags)).where(
            Note.user_id == user_id, Note.deleted_at.is_(None)
        )
        if pinned is not None:
            stmt = stmt.where(Note.pinned == pinned)
        if archived is not None:
            stmt = stmt.where(Note.archived == archived)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(or_(Note.title.ilike(like), Note.content.ilike(like)))
        if created_after:
            stmt = stmt.where(Note.created_at >= created_after)
        if created_before:
            stmt = stmt.where(Note.created_at <= created_before)

        if tags:
            lowered = [t.strip().lower() for t in tags if t.strip()]
            if lowered:
                if match == "all":
                    for tname in lowered:
                        sub = (
                            select(NoteTag.note_id)
                            .join(Tag, Tag.id == NoteTag.tag_id)
                            .where(Tag.user_id == user_id, Tag.name_lower == tname)
                        )
                        stmt = stmt.where(Note.id.in_(sub))
                else:
                    sub = (
                        select(NoteTag.note_id)
                        .join(Tag, Tag.id == NoteTag.tag_id)
                        .where(Tag.user_id == user_id, Tag.name_lower.in_(lowered))
                    )
                    stmt = stmt.where(Note.id.in_(sub))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = int(self.db.scalar(count_stmt) or 0)

        sort_col = {
            "created_at": Note.created_at,
            "updated_at": Note.updated_at,
            "title": Note.title,
        }.get(sort_by, Note.created_at)
        order_expr = asc(sort_col) if sort_dir.lower() == "asc" else desc(sort_col)

        items = list(
            self.db.scalars(
                stmt.order_by(desc(Note.pinned), order_expr, desc(Note.id))
                .offset(offset)
                .limit(limit)
            ).all()
        )
        return items, total

    def list_all_active(self, user_id: int) -> list[Note]:
        stmt = (
            select(Note)
            .options(selectinload(Note.tags))
            .where(Note.user_id == user_id, Note.deleted_at.is_(None))
        )
        return list(self.db.scalars(stmt).all())

    def create(
        self,
        user_id: int,
        title: str,
        content: str,
        pinned: bool,
        archived: bool,
        tags: list[Tag],
        embedding_json: str | None = None,
    ) -> Note:
        note = Note(
            user_id=user_id,
            title=title,
            content=content,
            pinned=pinned,
            archived=archived,
            embedding_json=embedding_json,
        )
        note.tags = tags
        self.db.add(note)
        self.db.flush()
        self.db.refresh(note)
        return note

    def soft_delete(self, note: Note) -> None:
        note.deleted_at = datetime.now(UTC)
        self.db.flush()

    def restore(self, note: Note) -> None:
        note.deleted_at = None
        self.db.flush()

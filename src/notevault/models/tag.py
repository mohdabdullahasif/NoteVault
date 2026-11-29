"""Tag and NoteTag association ORM models."""
from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from notevault.database import Base

if TYPE_CHECKING:
    from notevault.models.note import Note


class NoteTag(Base):
    """Many-to-many association between notes and tags."""

    __tablename__ = "note_tags"

    note_id: Mapped[int] = mapped_column(
        ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(
        ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    )


class Tag(Base):
    """User-scoped case-insensitive unique tag."""

    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("user_id", "name_lower", name="uq_user_tag_lower"),
        Index("ix_tags_user_lower", "user_id", "name_lower"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    name_lower: Mapped[str] = mapped_column(String(50), nullable=False)

    notes: Mapped[list[Note]] = relationship(
        "Note",
        secondary="note_tags",
        back_populates="tags",
    )

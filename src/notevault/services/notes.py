"""Note business logic service."""
from __future__ import annotations

from datetime import datetime

from fastapi import status
from sqlalchemy.orm import Session

from notevault.ai.embeddings import compute_embedding, serialize_embedding
from notevault.ai.search import rank_notes_semantic
from notevault.ai.tagger import suggest_tags_for_note
from notevault.config import Settings
from notevault.errors import AppError
from notevault.models.note import Note
from notevault.repositories.notes import NoteRepository
from notevault.repositories.tags import TagRepository
from notevault.schemas.note import (
    NoteCreate,
    NoteListResponse,
    NoteOut,
    NoteUpdate,
    SemanticSearchResult,
)
from notevault.schemas.tag import TagSuggestion


def to_note_out(note: Note) -> NoteOut:
    return NoteOut(
        id=note.id,
        title=note.title,
        content=note.content,
        pinned=note.pinned,
        archived=note.archived,
        deleted_at=note.deleted_at,
        created_at=note.created_at,
        updated_at=note.updated_at,
        tags=[t.name for t in note.tags],
    )


class NoteService:
    """Service layer for note CRUD, search, and tag suggestions."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.notes = NoteRepository(db)
        self.tags = TagRepository(db)

    def create_note(self, user_id: int, data: NoteCreate) -> NoteOut:
        tag_objs = self.tags.get_or_create_many(user_id, data.tags)
        emb_json = None
        if self.settings.enable_ai:
            emb_json = serialize_embedding(compute_embedding(f"{data.title} {data.content}"))
        note = self.notes.create(
            user_id=user_id,
            title=data.title,
            content=data.content,
            pinned=data.pinned,
            archived=data.archived,
            tags=tag_objs,
            embedding_json=emb_json,
        )
        return to_note_out(note)

    def get_note(self, user_id: int, note_id: int) -> NoteOut:
        note = self.notes.get_by_id(user_id, note_id)
        if note is None:
            raise AppError("note_not_found", "Note not found", status.HTTP_404_NOT_FOUND)
        return to_note_out(note)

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
    ) -> NoteListResponse:
        items, total = self.notes.list_notes(
            user_id=user_id,
            tags=tags,
            match=match,
            pinned=pinned,
            archived=archived,
            q=q,
            created_after=created_after,
            created_before=created_before,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )
        return NoteListResponse(
            total=total,
            limit=limit,
            offset=offset,
            items=[to_note_out(n) for n in items],
        )

    def update_note(self, user_id: int, note_id: int, data: NoteUpdate) -> NoteOut:
        note = self.notes.get_by_id(user_id, note_id)
        if note is None:
            raise AppError("note_not_found", "Note not found", status.HTTP_404_NOT_FOUND)

        if data.title is not None:
            note.title = data.title
        if data.content is not None:
            note.content = data.content
        if data.pinned is not None:
            note.pinned = data.pinned
        if data.archived is not None:
            note.archived = data.archived
        if data.tags is not None:
            note.tags = self.tags.get_or_create_many(user_id, data.tags)
        if self.settings.enable_ai and (data.title is not None or data.content is not None):
            note.embedding_json = serialize_embedding(
                compute_embedding(f"{note.title} {note.content}")
            )
        self.db.flush()
        self.db.refresh(note)
        return to_note_out(note)

    def delete_note(self, user_id: int, note_id: int) -> None:
        note = self.notes.get_by_id(user_id, note_id)
        if note is None:
            raise AppError("note_not_found", "Note not found", status.HTTP_404_NOT_FOUND)
        self.notes.soft_delete(note)

    def restore_note(self, user_id: int, note_id: int) -> NoteOut:
        note = self.notes.get_by_id(user_id, note_id, include_deleted=True)
        if note is None or note.deleted_at is None:
            raise AppError("note_not_found", "Deleted note not found", status.HTTP_404_NOT_FOUND)
        self.notes.restore(note)
        return to_note_out(note)

    def semantic_search(
        self, user_id: int, query: str, hybrid: bool = False, limit: int = 20
    ) -> list[SemanticSearchResult]:
        if not self.settings.enable_ai:
            raise AppError("ai_disabled", "AI search is disabled", status.HTTP_503_SERVICE_UNAVAILABLE)
        all_notes = self.notes.list_all_active(user_id)
        ranked = rank_notes_semantic(query, all_notes, hybrid=hybrid, limit=limit)
        return [SemanticSearchResult(note=to_note_out(n), score=score) for n, score in ranked]

    def suggest_tags(self, user_id: int, note_id: int) -> list[TagSuggestion]:
        if not self.settings.enable_ai:
            raise AppError("ai_disabled", "AI tagging is disabled", status.HTTP_503_SERVICE_UNAVAILABLE)
        note = self.notes.get_by_id(user_id, note_id)
        if note is None:
            raise AppError("note_not_found", "Note not found", status.HTTP_404_NOT_FOUND)
        user_notes = self.notes.list_all_active(user_id)
        suggestions = suggest_tags_for_note(note, user_notes, top_k=5)
        return [TagSuggestion(name=name, confidence=conf) for name, conf in suggestions]

    def related_notes(self, user_id: int, note_id: int, limit: int = 5) -> list[SemanticSearchResult]:
        if not self.settings.enable_ai:
            raise AppError("ai_disabled", "AI search is disabled", status.HTTP_503_SERVICE_UNAVAILABLE)
        note = self.notes.get_by_id(user_id, note_id)
        if note is None:
            raise AppError("note_not_found", "Note not found", status.HTTP_404_NOT_FOUND)
        others = [n for n in self.notes.list_all_active(user_id) if n.id != note_id]
        ranked = rank_notes_semantic(f"{note.title} {note.content}", others, hybrid=False, limit=limit)
        return [SemanticSearchResult(note=to_note_out(n), score=score) for n, score in ranked]

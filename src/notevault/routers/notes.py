"""Notes CRUD, semantic search, and tag suggestion routes."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from notevault.config import Settings, get_settings
from notevault.database import get_db
from notevault.dependencies import get_current_user
from notevault.models.user import User
from notevault.schemas.note import (
    NoteCreate,
    NoteListResponse,
    NoteOut,
    NoteUpdate,
    SemanticSearchResult,
)
from notevault.schemas.tag import TagSuggestion
from notevault.services.notes import NoteService

router = APIRouter(prefix="/notes", tags=["notes"])


@router.post("", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def create_note(
    data: NoteCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NoteOut:
    return NoteService(db, settings).create_note(user.id, data)


@router.get("", response_model=NoteListResponse)
def list_notes(
    tag: list[str] | None = Query(default=None),
    match: str = Query(default="any", pattern="^(all|any)$"),
    pinned: bool | None = None,
    archived: bool | None = None,
    q: str | None = None,
    created_after: datetime | None = None,
    created_before: datetime | None = None,
    sort_by: str = Query(default="created_at", pattern="^(created_at|updated_at|title)$"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NoteListResponse:
    return NoteService(db, settings).list_notes(
        user_id=user.id,
        tags=tag,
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


@router.get("/search/semantic", response_model=list[SemanticSearchResult])
def semantic_search(
    q: str = Query(..., min_length=1),
    hybrid: bool = False,
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[SemanticSearchResult]:
    return NoteService(db, settings).semantic_search(user.id, q, hybrid=hybrid, limit=limit)


@router.get("/export")
def export_notes(
    fmt: str = Query(default="json", pattern="^(json|markdown)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    notes = NoteService(db, settings).list_notes(user_id=user.id, limit=1000, offset=0).items
    if fmt == "markdown":
        lines = []
        for n in notes:
            tags_str = ", ".join(n.tags)
            lines.append(f"# {n.title}\n\nTags: {tags_str}\n\n{n.content}\n\n---\n")
        return Response(content="\n".join(lines), media_type="text/markdown")
    import json

    payload = [n.model_dump(mode="json") for n in notes]
    return Response(content=json.dumps(payload, indent=2), media_type="application/json")


@router.get("/{note_id}", response_model=NoteOut)
def get_note(
    note_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NoteOut:
    return NoteService(db, settings).get_note(user.id, note_id)


@router.put("/{note_id}", response_model=NoteOut)
def replace_note(
    note_id: int,
    data: NoteCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NoteOut:
    upd = NoteUpdate(
        title=data.title,
        content=data.content,
        pinned=data.pinned,
        archived=data.archived,
        tags=data.tags,
    )
    return NoteService(db, settings).update_note(user.id, note_id, upd)


@router.patch("/{note_id}", response_model=NoteOut)
def update_note(
    note_id: int,
    data: NoteUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NoteOut:
    return NoteService(db, settings).update_note(user.id, note_id, data)


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(
    note_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    NoteService(db, settings).delete_note(user.id, note_id)


@router.post("/{note_id}/restore", response_model=NoteOut)
def restore_note(
    note_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> NoteOut:
    return NoteService(db, settings).restore_note(user.id, note_id)


@router.get("/{note_id}/suggest-tags", response_model=list[TagSuggestion])
def suggest_tags(
    note_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[TagSuggestion]:
    return NoteService(db, settings).suggest_tags(user.id, note_id)


@router.get("/{note_id}/related", response_model=list[SemanticSearchResult])
def related_notes(
    note_id: int,
    limit: int = Query(default=5, ge=1, le=20),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[SemanticSearchResult]:
    return NoteService(db, settings).related_notes(user.id, note_id, limit=limit)

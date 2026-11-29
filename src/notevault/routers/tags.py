"""Tag management routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from notevault.database import get_db
from notevault.dependencies import get_current_user
from notevault.models.user import User
from notevault.schemas.tag import TagCreate, TagOut
from notevault.services.tags import TagService

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("", response_model=list[TagOut])
def list_tags(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TagOut]:
    return TagService(db).list_tags(user.id)


@router.post("", response_model=TagOut, status_code=status.HTTP_201_CREATED)
def create_tag(
    data: TagCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TagOut:
    return TagService(db).create_tag(user.id, data.name)


@router.patch("/{tag_id}", response_model=TagOut)
def rename_tag(
    tag_id: int,
    data: TagCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TagOut:
    return TagService(db).rename_tag(user.id, tag_id, data.name)


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tag(
    tag_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    TagService(db).delete_tag(user.id, tag_id)

"""Scheduled cleanup tasks for expired tokens and aged soft-deleted notes."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from notevault.models.note import Note
from notevault.repositories.tokens import TokenRepository


def cleanup_expired_records(db: Session, retention_days: int = 30) -> dict[str, int]:
    """Purge expired blacklist/refresh tokens and hard-delete notes soft-deleted > *retention_days*."""
    tokens_removed = TokenRepository(db).cleanup_expired()
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    res = db.execute(
        delete(Note).where(Note.deleted_at.is_not(None), Note.deleted_at < cutoff)
    )
    notes_purged = int(getattr(res, "rowcount", 0) or 0)
    db.flush()
    return {"tokens_removed": tokens_removed, "notes_purged": notes_purged}
